"""Local-only full Compose replacement and rollback rehearsal; no production endpoint.

Cached images, empty disposable PostgreSQL, synthetic history, internal network,
no published ports, no external mail/AI. Refuses Docker-over-SSH/TCP contexts.
"""

import copy
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

import job_alert_replacement as procedure

OLD = "sha256:5549ed077074e9a6426ddc90ddb7598682dd6b2f53c0d6f9a8d4825dff8df32f"
NEW = "sha256:8b202812299f94ea74a4b6d5170524939e39dd08b862464ee33c64dfcb79395c"


def run(args, **kwargs):
    return subprocess.run(args, check=True, capture_output=True, text=True, **kwargs)


def output(args):
    return run(args).stdout.strip()


def inspect(*names):
    return json.loads(output(["docker", "inspect", *names]))


def global_snapshot():
    ids = output(["docker", "ps", "-q"]).split()
    return {r["Id"]: (r["Image"], r["State"]["StartedAt"]) for r in inspect(*ids)} if ids else {}


class LocalAdapter:
    def __init__(self, path, project, report):
        self.path, self.project, self.report = path, project, report
        self.target = "/" + project + "-worker-1"
        self.rollback_mode = False
        self.fault = None
        self.fault_used = False
        self.history = []

    def compose(self, *args):
        return ["docker", "compose", "-p", self.project, "-f", str(self.path), *args]

    def snapshot(self):
        ids = output(self.compose("ps", "-q")).split()
        return inspect(*ids) if ids else []

    def admission_gate(self, image):
        procedure.require(self.project.startswith("enter-local-job-alert-"), "nonlocal_project")
        procedure.require(image == NEW, "unexpected_image")
        procedure.require(inspect(OLD, NEW)[0]["Id"] == OLD, "rollback_image_missing")
        old, new = inspect(OLD, NEW)
        procedure.require(
            new["RootFS"]["Layers"][: len(old["RootFS"]["Layers"])] == old["RootFS"]["Layers"],
            "image_not_cache_only",
        )
        procedure.require(self.path.is_file() and not self.path.is_symlink(), "unsafe_config")
        self.safety_gate()

    def signup_gate(self):
        procedure.require(self.project.startswith("enter-local-job-alert-"), "nonlocal_project")

    def proposed(self, image):
        before = json.loads(self.path.read_bytes())
        changed = copy.deepcopy(before)
        changed["services"]["worker"]["image"] = image
        check = copy.deepcopy(changed)
        check["services"]["worker"]["image"] = before["services"]["worker"]["image"]
        procedure.require(check == before, "extra_service_change")
        return json.dumps(changed, indent=2).encode()

    def up(self):
        result = run(
            self.compose("up", "-d", "--no-deps", "--no-build", "--pull", "never", "worker"),
            timeout=45,
        )
        self.history.append(
            {
                "action": "up",
                "rollback": self.rollback_mode,
                "time": time.time(),
                "output": result.stderr,
            }
        )
        if (
            self.fault == "compose_return_failure"
            and not self.rollback_mode
            and not self.fault_used
        ):
            self.fault_used = True
            raise RuntimeError("synthetic_error_after_compose_recreated_worker")

    def after_up(self):
        if self.fault == "health" and not self.fault_used:
            self.fault_used = True
            # Corrupt only a synthetic heartbeat, not the command or timeout.
            code = (
                "from pathlib import Path;"
                "Path('/tmp/enter-job-alert-heartbeat').write_text('invalid')"
            )
            for _ in range(40):
                exists = subprocess.run(
                    ["docker", "exec", self.target, "test", "-f", "/tmp/enter-job-alert-heartbeat"],
                    capture_output=True,
                )
                if exists.returncode == 0:
                    run(["docker", "exec", self.target, "python", "-c", code])
                    break
                time.sleep(0.1)
            else:
                raise RuntimeError("synthetic heartbeat was not created")

    def safety_gate(self):
        # Production admission additionally needs current CPU, leases, backup age and
        # monitoring. Local tests exercise these boundary failures separately.
        procedure.require(
            os.statvfs(self.path.parent).f_bavail * os.statvfs(self.path.parent).f_frsize
            > 5 * 1024**3,
            "disk_floor",
        )
        db = self.project + "-db-1"
        row = inspect(db)[0]
        procedure.require(row["State"]["Running"], "database_stopped")
        procedure.require(
            row["State"].get("Health", {}).get("Status") == "healthy", "database_unhealthy"
        )

    def fixture_state(self):
        code = r"""
import os,json,psycopg
from pathlib import Path
with psycopg.connect(os.environ['DATABASE_URL']) as c:
 with c.cursor() as q:
  q.execute('SELECT state,count(*) FROM talent_candidatejobemail GROUP BY state')
  emails=dict(q.fetchall())
  q.execute('SELECT email_state,count(*) FROM talent_candidaterolealert GROUP BY email_state')
  roles=dict(q.fetchall())
print(json.dumps({'emails':emails,'roles':roles,'sentinels':[Path('/fixture-a/sentinel').read_text(),Path('/fixture-b/sentinel').read_text()]}))
"""
        return json.loads(output(["docker", "exec", self.target, "python", "-c", code]))


def main():
    if os.environ.get("DOCKER_HOST", "").startswith(("ssh:", "tcp:", "http:")):
        raise RuntimeError("Local Docker only")
    context = json.loads(output(["docker", "context", "inspect"]))[0]
    endpoint = context["Endpoints"]["docker"]["Host"]
    if not endpoint.startswith("unix:"):
        raise RuntimeError("Local Unix-socket Docker context required")
    token = uuid.uuid4().hex[:10]
    project = "enter-local-job-alert-" + token
    destination = Path(sys.argv[1]).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="enter-job-alert-rehearsal-"))
    path = scratch / "compose.json"
    run(["docker", "image", "inspect", OLD, NEW, "postgres:17-alpine"])
    previous = global_snapshot()
    env = {
        "APP_ENV": "test",
        "DEBUG": "true",
        "TESTING": "true",
        "DATABASE_URL": "postgresql://fixture:synthetic@db:5432/fixture",
        "EMAIL_BACKEND": "django.core.mail.backends.smtp.EmailBackend",
        "EMAIL_HOST": "smtp.synthetic.invalid",
        "EMAIL_HOST_USER": "synthetic",
        "EMAIL_HOST_PASSWORD": "synthetic-only",
        "EMAIL_USE_TLS": "true",
        "EMAIL_USE_SSL": "false",
        "DEFAULT_FROM_EMAIL": "jobs@enter.careers",
        "FRONTEND_URL": "https://enter.careers",
        "CANDIDATE_JOB_EMAIL_ENABLED": "true",
        "RESUME_AI_ENABLED": "false",
        "RESUME_HYBRID_AI_ENABLED": "false",
        "RESUME_AI_ALLOW_PAID": "false",
        "GEMINI_API_KEY": "",
        "RESUME_AI_API_KEY": "",
    }
    config = {
        "services": {
            "db": {
                "image": "postgres:17-alpine",
                "pull_policy": "never",
                "environment": {
                    "POSTGRES_USER": "fixture",
                    "POSTGRES_PASSWORD": "synthetic",
                    "POSTGRES_DB": "fixture",
                },
                "mem_limit": "384m",
                "cpus": 0.25,
                "tmpfs": ["/var/lib/postgresql/data:rw,size=256m"],
                "healthcheck": {
                    "test": ["CMD", "pg_isready", "-U", "fixture", "-d", "fixture"],
                    "interval": "5s",
                    "timeout": "3s",
                    "retries": 20,
                },
            },
            "worker": {
                "image": OLD,
                "platform": "linux/amd64",
                "pull_policy": "never",
                "environment": env,
                "command": ["python", "manage.py", "run_candidate_job_alerts", "--loop"],
                "mem_limit": "384m",
                "memswap_limit": "768m",
                "cpus": 1,
                "read_only": True,
                "init": True,
                "restart": "unless-stopped",
                "tmpfs": ["/tmp:rw,size=64m"],
                "volumes": [
                    "fixture_a:/fixture-a",
                    "fixture_b:/fixture-b",
                    "media:/app/backend/media",
                ],
                "healthcheck": {
                    "test": [
                        "CMD",
                        "python",
                        "manage.py",
                        "check_candidate_job_alerts",
                        "--real-delivery",
                        "--worker",
                    ],
                    "interval": "30s",
                    "timeout": "10s",
                    "start_period": "30s",
                    "retries": 3,
                },
            },
        },
        "networks": {"default": {"internal": True}},
        "volumes": {"fixture_a": {}, "fixture_b": {}, "media": {}},
    }
    path.write_text(json.dumps(config, indent=2))
    adapter = LocalAdapter(path, project, destination)
    report = {
        "host": platform.machine(),
        "worker_architecture": "amd64-emulated",
        "project": project,
        "network_internal": True,
        "published_ports": [],
        "production_connections": False,
        "scenarios": [],
    }
    try:
        run(adapter.compose("up", "-d", "--no-build", "--pull", "never", "db"))
        for _ in range(60):
            if inspect(project + "-db-1")[0]["State"].get("Health", {}).get("Status") == "healthy":
                break
            time.sleep(1)
        else:
            raise RuntimeError("Local PostgreSQL startup deadline")
        migration = run(
            adapter.compose(
                "run", "--rm", "--no-deps", "worker", "python", "manage.py", "migrate", "--noinput"
            ),
            timeout=120,
        )
        (destination / "local-migrations.log").write_text(migration.stdout)
        seed = r"""
import django,os
os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings');django.setup()
from django.contrib.auth.models import User
from django.utils import timezone
from talent.models import CandidateProfile
from talent.discovery_models import CandidateJobEmail,CandidateRoleAlert,CandidateRoleWatch
from pathlib import Path
u=User.objects.create(username='synthetic-rehearsal',email='synthetic@example.invalid',is_active=False)
p=CandidateProfile.objects.create(user=u,full_name='Synthetic Rehearsal')
CandidateRoleWatch.objects.create(candidate=p,enabled=False)
for state in ['sent','cancelled']:
 e=CandidateJobEmail.objects.create(candidate=p,state=state,attempts=1,sent_at=timezone.now())
 CandidateRoleAlert.objects.create(candidate=p,opportunity_id='synthetic-'+state,email_state=state,delivery=e)
for name in ['a','b']:Path('/fixture-'+name+'/sentinel').write_text('synthetic-preserved-'+name)
"""
        # Fixture-only root initializes the two test volumes; runtime worker stays nobody.
        run(
            adapter.compose(
                "run",
                "--rm",
                "--no-deps",
                "--user",
                "0",
                "--entrypoint",
                "python",
                "worker",
                "-c",
                seed,
            ),
            timeout=30,
        )
        adapter.up()
        baseline = adapter.snapshot()
        target = next(r for r in baseline if r["Name"] == adapter.target)
        old_ready = procedure.observe(adapter, baseline, target, OLD, 2, time.monotonic() + 120, 10)
        state = adapter.fixture_state()
        report["old_baseline"] = old_ready
        original_bytes = path.read_bytes()
        started = time.monotonic()
        result = procedure.replace(adapter, NEW)
        report["scenarios"].append(
            {
                "name": "real_replacement_with_semantic_validation",
                "status": "PASS",
                "seconds": time.monotonic() - started,
                "probes": result["probes"],
            }
        )
        procedure.require(adapter.fixture_state() == state, "fixture_data_changed")
        rollback = procedure.restore(
            adapter,
            result["before_bytes"],
            result["proposed"],
            result["baseline"],
            result["target"],
        )
        procedure.require(path.read_bytes() == original_bytes, "rollback_config_bytes_changed")
        procedure.require(adapter.fixture_state() == state, "rollback_fixture_changed")
        report["scenarios"].append(
            {"name": "real_explicit_rollback", "status": "PASS", "probes": rollback["probes"]}
        )
        for fault in ["health", "compose_return_failure"]:
            adapter.rollback_mode = False
            adapter.fault, adapter.fault_used = fault, False
            before_target = next(r for r in adapter.snapshot() if r["Name"] == adapter.target)
            try:
                procedure.replace(adapter, NEW)
            except procedure.GateError as exc:
                procedure.require("rollback_verified" in str(exc), "rollback_not_verified")
            else:
                raise RuntimeError("Injected fault was not detected:" + fault)
            procedure.require(path.read_bytes() == original_bytes, "fault_config_not_restored")
            procedure.require(adapter.fixture_state() == state, "fault_data_not_preserved")
            after_target = next(r for r in adapter.snapshot() if r["Name"] == adapter.target)
            procedure.validate_replacement(before_target, after_target, OLD)
            report["scenarios"].append({"name": "real_rollback_after_" + fault, "status": "PASS"})
        report["fixture_history_and_files_preserved"] = True
        report["health_timeout_seconds"] = 10
        report["resource_limits_unchanged"] = True
        report["status"] = "PASS"
    finally:
        report["actions"] = adapter.history
        (destination / "rehearsal-result.json").write_text(json.dumps(report, indent=2) + "\n")
        # Only this randomly named local project and its synthetic volumes are removed.
        run(adapter.compose("down", "--volumes", "--remove-orphans"), timeout=45)
        after = global_snapshot()
        procedure.require(
            all(after.get(k) == v for k, v in previous.items()), "unrelated_local_container_changed"
        )
        report["scratch_resources_removed"] = True
        report["unrelated_local_containers_unchanged"] = True
        (destination / "rehearsal-result.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
