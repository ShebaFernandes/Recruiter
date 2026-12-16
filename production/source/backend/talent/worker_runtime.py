"""Run untrusted parsing in a disposable process, never in the supervisor."""
import json
import logging
import os
import resource
import subprocess
import sys
from datetime import timedelta
from urllib.parse import quote, urlsplit, urlunsplit

from django.conf import settings
from django.utils import timezone

from .models import ResumeProcessingJob, WorkerHeartbeat
from .resume_processing import FAILURE_KINDS, _claim_job, _retry_or_fail
from .worker_health import write_heartbeat

logger = logging.getLogger(__name__)


def _limit_child_resources():
    # Applied after fork and before Django/PDF libraries start in the child.
    memory = settings.RESUME_WORKER_CHILD_MEMORY_MB * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
    cpu = max(10, settings.RESUME_PROCESS_HARD_TIMEOUT_SECONDS - 5)
    resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu))


def heartbeat(worker_id, state="idle"):
    WorkerHeartbeat.objects.update_or_create(
        worker_id=worker_id, defaults={"seen_at": timezone.now(), "state": state}
    )
    write_heartbeat(state, settings.RESUME_WORKER_HEALTH_SECONDS)


def worker_available():
    return WorkerHeartbeat.objects.filter(
        seen_at__gte=timezone.now() - timedelta(seconds=settings.RESUME_WORKER_HEALTH_SECONDS),
        state__in=["idle", "processing"],
    ).exists()


def child_environment():
    """Reuse the exact isolated database and storage environment for bounded children."""
    environment = dict(os.environ)
    # Tests and isolated staging may override the connection's database name. The child
    # must NEVER fall back to the parent's development database URL in that case.
    database = settings.DATABASES["default"]
    if database["ENGINE"] == "django.db.backends.sqlite3":
        # A subprocess needs the same on-disk database, never a fresh memory DB.
        name = str(database["NAME"])
        if name == ":memory:" or name.startswith("file:"):
            raise ValueError("Resume subprocesses require a file-backed SQLite database.")
        environment["DATABASE_URL"] = "sqlite:///" + name
    else:
        database_url = urlsplit(environment.get("DATABASE_URL", "postgresql://"))
        credentials = quote(str(database.get("USER", "")), safe="")
        credentials += ":" + quote(str(database.get("PASSWORD", "")), safe="")
        host = str(database.get("HOST") or "localhost")
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        port = str(database.get("PORT") or 5432)
        environment["DATABASE_URL"] = urlunsplit(database_url._replace(
            scheme="postgresql", netloc=f"{credentials}@{host}:{port}",
            path="/" + quote(str(database["NAME"]), safe=""),
        ))
    if settings.TESTING:
        environment["TESTING"] = "true"
    environment["MEDIA_ROOT"] = str(settings.MEDIA_ROOT)
    return environment


def run_bounded_job(job_id, idempotency_key=None):
    claimed, outcome = _claim_job(job_id, idempotency_key)
    if not claimed:
        return outcome
    command = [sys.executable, str(settings.BASE_DIR / "manage.py"),
               "process_resume_job", str(job_id), "--attempt", str(claimed.attempts),
               "--locked-at", claimed.locked_at.isoformat()]
    environment = child_environment()
    try:
        result = subprocess.run(
            command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, check=True,
            env=environment,
            timeout=settings.RESUME_PROCESS_HARD_TIMEOUT_SECONDS,
            preexec_fn=_limit_child_resources if sys.platform.startswith('linux') else None,
        )
        if sys.platform.startswith('linux'):
            peak_kb = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
            logger.info('resume_child_peak_kb job_id=%s peak_kb=%s', job_id, peak_kb)
        report = json.loads(result.stdout.strip().splitlines()[-1])
        if report.get("failure_kind") in FAILURE_KINDS:
            logger.warning("resume_processing_failure job_id=%s failure_kind=%s",
                           job_id, report["failure_kind"])
        return report["outcome"]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError) as error:
        # No stdout/stderr here: parser diagnostics may contain document contents.
        logger.warning("resume_child_failed job_id=%s", job_id)
        job = ResumeProcessingJob.objects.filter(pk=job_id).first()
        if not job:
            return "missing"
        if job.state == "completed":
            return "duplicate"
        if job.state == "processing":
            message = (
                "The processing worker could not start. Your file is saved; please retry."
                if isinstance(error, OSError)
                else "Processing could not finish safely. Your file is saved; please retry."
            )
            if isinstance(error, subprocess.TimeoutExpired):
                message = "Processing exceeded its safe resource limit."
            return _retry_or_fail(
                job_id, message, claimed=claimed,
            )
        # Startup failures leave the message outstanding for redelivery.
        return "busy"


def preview_fields(owner_kind, owner_id, timeout=None):
    """Read-only extraction preview under the existing child's memory/CPU boundary."""
    command = [sys.executable, str(settings.BASE_DIR / 'manage.py'),
               'preview_resume_fields', owner_kind, str(owner_id)]
    try:
        result = subprocess.run(command,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            text=True,check=True,env=child_environment(),
            timeout=min(timeout or settings.RESUME_PROCESS_HARD_TIMEOUT_SECONDS,
                        settings.RESUME_PROCESS_HARD_TIMEOUT_SECONDS),
            preexec_fn=_limit_child_resources if sys.platform.startswith('linux') else None)
        return json.loads(result.stdout.strip().splitlines()[-1])
    except (OSError,subprocess.SubprocessError,ValueError,KeyError,IndexError):
        return {'status':'preview_failed','assessments':{}}
