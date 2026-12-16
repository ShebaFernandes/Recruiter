"""Conservative local extraction: only explicit action statements, with verbatim sources.

No provider calls or inferred competence. More sophisticated extraction can be added
under a separately consented and budgeted extractor version.
"""

import logging
import re
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models.signals import post_save, pre_delete
from django.dispatch import receiver
from django.utils import timezone

from .intelligence_services import add_excerpt, create_assertion
from .models import (
    EngineeringExtractionJob,
    EngineeringMeasurement,
    EngineeringProject,
    EngineeringSignal,
    EngineeringSource,
    Resume,
)

logger = logging.getLogger(__name__)
VERSION = "rules-v4"
ACTION = re.compile(
    (
        r"\b(built|designed|implemented|developed|deployed|optimized|optimised|reduced|resolved|migrated|trained|"
        r"fine-tuned|maintained|operated|launched|created|debugged|scaled|led|owned|integrated)\b"
    ),
    re.I,
)
NEGATIVE = re.compile(
    (
        r"\b(no experience|never|did not|didn't|not responsible|not involved|"
        r"not implemented|not built|not trained|not deployed|without implementing)\b"
    ),
    re.I,
)
# Specific action plus technical context; a skills list cannot create a finding.
RULES = {
    "backend-event-driven-architecture": r"kafka|sqs|rabbitmq|event.driven|idempotenc|dead.letter",
    "backend-database-design": r"schema|indexing|database design|partitioned table",
    "backend-database-optimisation": r"query tun|query optim|connection pool",
    "backend-api-architecture": r"\bapi[s]?\b|grpc|graphql",
    "backend-caching-architecture": r"redis|cache invalidation|distributed cach",
    "backend-distributed-systems": (
        r"distributed system|replication|consistency protocol|"
        r"distributed transaction"
    ),
    "backend-system-migration": r"monolith|zero.downtime|database migration",
    "frontend-frontend-architecture": (
        r"frontend architecture|react application|vue application|"
        r"angular application"
    ),
    "frontend-state-management": r"redux|optimistic update|state management",
    "frontend-accessibility": r"wcag|screen reader|keyboard navigation|accessibility",
    "frontend-design-systems": r"design system|component librar",
    "frontend-testing-depth": r"playwright|cypress|visual regression|end.to.end test",
    "mobile-app-ownership": r"android app|ios app|mobile app|flutter app|react native app",
    "mobile-native-integrations": r"native module|platform api|native sdk",
    "mobile-offline-first-systems": r"offline.first|conflict resolution|offline sync",
    "mobile-release-ownership": r"app store|play store|mobile rollout",
    "mobile-crash-stability-engineering": r"\banr[s]?\b|crash.free|mobile crash",
    "ai_ml-model-training-ownership": (
        r"(?:trained|training) (?:a |the |custom )?"
        r"(?:model|transformer|cnn|neural network)"
    ),
    "ai_ml-fine-tuning-depth": r"fine.tun|qlora|\blora\b",
    "ai_ml-inference-engineering": r"inference|quantisation|quantization|model serving",
    "ai_ml-api-integration": r"(?:openai|anthropic|gemini|llm) api|api.based (?:ai|llm)",
    "ai_ml-rag-retrieval-depth": r"\brag\b|rerank|retrieval pipeline|embedding pipeline",
    "ai_ml-evaluation-ownership": r"evaluation (?:pipeline|dataset|set)|benchmark suite",
    "data_science-experimentation-ownership": r"a/b test|ab test|randomized experiment",
    "data_science-causal-inference": r"causal inference|difference.in.differences|treatment effect",
    "data_science-forecasting-depth": r"forecast|time.series|backtest",
    "data_science-product-analytics": r"funnel|cohort|retention analys",
    "data_science-risk-fraud-modelling": r"fraud model|credit scor|risk model",
    "devops_sre-infrastructure-as-code": r"terraform|pulumi|infrastructure.as.code",
    "devops_sre-kubernetes-depth": r"kubernetes|\bk8s\b",
    "devops_sre-ci-cd-architecture": r"ci/cd|deployment pipeline|rollback pipeline",
    "devops_sre-observability": r"prometheus|grafana|opentelemetry|observability|distributed trac",
    "devops_sre-disaster-recovery": r"disaster recovery|failover|recovery test",
    "universal-0-to-1-builder": r"from scratch|0.to.1|zero.to.one",
    "universal-production-debugging": (
        r"outage|production incident|production bottleneck|"
        r"memory leak"
    ),
    "universal-performance-optimisation": r"latency|throughput|performance|cpu usage|memory usage",
    "universal-architecture-decisions": (
        r"architecture decision|chose .+ (?:over|because)|"
        r"selected .+ because"
    ),
}
SCALE = re.compile(
    (
        r"(\d+(?:\.\d+)?)\s*(million|thousand|m|k)?\s*(events?|requests?|"
        r"transactions?)\s*(?:/|per\s*)(day|second|sec)\b"
    ),
    re.I,
)


def enabled():
    return getattr(settings, "ENGINEERING_EXTRACTION_ENABLED", False)


def enqueue_resume(resume):
    if (resume.candidate_id is not None and enabled()
            and resume.processing_status == "completed" and resume.scan_status == "clean"):
        job = EngineeringExtractionJob.objects.get_or_create(
            resume=resume, extractor_version=VERSION
        )[0]
        from .engineering_ai import enqueue_ai

        enqueue_ai(resume)
        return job
    return None


@receiver(post_save, sender=Resume, dispatch_uid="engineering_queue_resume")
def queue_completed_resume(sender, instance, **kwargs):
    if instance.processing_status == "completed" and instance.scan_status == "clean" and enabled():
        # Never roll back a successfully processed resume if this separate queue is unavailable.
        transaction.on_commit(lambda: enqueue_resume(instance), robust=True)


class EngineeringInputLimit(Exception):
    pass


def _extract(job):
    resume = Resume.objects.select_related("candidate").get(pk=job.resume_id)
    data = resume.extracted_data or {}
    if resume.processing_status != "completed" or resume.scan_status != "clean":
        return "skipped", 0
    if data.get("_identity_issue"):
        return "skipped", 0
    text = data.get("raw_text", "")
    if not isinstance(text, str) or not text.strip():
        return "skipped", 0
    if len(text) > 50000 or data.get("_text_truncated"):
        raise EngineeringInputLimit()
    # Keep all original text, but bound processing work. No outbound data transfer occurs.
    source = EngineeringSource.objects.create(
        candidate=resume.candidate,
        resume=resume,
        kind="candidate_claim",
        version=resume.version,
        original_text=text,
    )
    signals = {s.key: s for s in EngineeringSignal.objects.all()}
    if not signals:
        raise RuntimeError("Engineering catalog must be installed before extraction.")
    from .engineering_details import assertion_fields, measurements

    project = None
    count = 0
    heading = None
    heading_excerpt = None
    offset = 0
    for line in text.splitlines(keepends=True):
        line_offset = offset
        offset += len(line)
        quote = line.strip()
        title = re.fullmatch(r"(?i)project\s*:\s*(.{1,220})", quote)
        if title:
            heading = title[1].strip()
            heading_excerpt = quote
            project = None
            continue
        if re.fullmatch(
            r"(?i)(skills|education|work experience|employment|certifications):?", quote
        ):
            heading = heading_excerpt = project = None
        if len(quote) > 2000 and ACTION.search(quote):
            raise EngineeringInputLimit()
        from .backend_evidence_guard import EXPLICIT_TEST_WORK, maturity_evidence

        if not quote or len(quote) > 2000:
            continue
        quality = bool(EXPLICIT_TEST_WORK.search(quote))
        maturity = maturity_evidence(quote)
        explicit_maturity = bool(
            heading
            and maturity
            and maturity[0] != "staging"
            and re.match(
                r"(?i)^(?:(?:the|this) (?:service|system|project|application)|this)\b", quote
            )
            and re.search(r"\b(?:is|was|remained)\b", quote, re.I)
            and not re.search(r"\b(?:planned|proposed|will|would|intend)\b", quote, re.I)
        )
        ordinary = bool(
            ACTION.search(quote)
            and not NEGATIVE.search(quote)
            and not re.search(r"\b(?:not|never|no)\b", quote, re.I)
        )
        keys = [
            key
            for key, pattern in RULES.items()
            if ordinary and key in signals and re.search(pattern, quote, re.I)
        ]
        if quality:
            keys.append("universal-engineering-quality")
        if explicit_maturity or (ordinary and maturity and maturity[0] != "staging"):
            keys.append("universal-production-depth")
        scale = SCALE.search(quote)
        if ordinary and scale and "backend-system-scale" in signals:
            keys.append("backend-system-scale")
        keys = [key for key in keys if key in signals]
        if not keys:
            continue
        if project is None:
            project = EngineeringProject.objects.create(
                candidate=resume.candidate,
                name=heading or f"Resume v{resume.version}: project context not established",
                description=heading_excerpt
                or ("Source grouping only. Project name, employment and ownership require review."),
            )
        start = line_offset + len(line) - len(line.lstrip())
        excerpt = add_excerpt(source, quote, {"char_start": start, "char_end": start + len(quote)})
        details = {}
        if re.search(r"\b(?:I|personally|we|team)\b", quote):
            details["personal_contribution"] = {"value": quote, "quote": quote}
        for field, pattern in [
            ("outcome", r"\b(?:reduced|improved|increased|saved|prevented)\b"),
            ("ownership", r"\b(?:owned|led|personally built)\b"),
            ("architecture_decision", r"\b(?:chose|selected|decided)\b"),
            ("constraint", r"\b(?:limited|budget|constraint|deadline)\b"),
        ]:
            if re.search(pattern, quote, re.I):
                details[field] = {"value": quote, "quote": quote}
        if maturity:
            details["production_depth"] = {"value": maturity[1], "quote": quote}
        demonstrated = re.search(r"\b(?:in|during) (20\d{2}(?:-\d{2}(?:-\d{2})?)?)\b", quote, re.I)
        if demonstrated:
            from .engineering_details import validate_details

            proposed = {"demonstrated_date": {"value": demonstrated[1], "quote": quote}}
            try:
                validate_details(proposed, text)
                details.update(proposed)
            except Exception:
                pass
        for key in dict.fromkeys(keys):
            # Rule proposals must not bypass the same P0 publication policy as AI.
            from .engineering_contract import VALIDATION_POLICY_VERSION, validate_semantics

            proposed = {
                "signal_key": key,
                "quote": quote,
                "finding": quote,
                "origin": "candidate_claim",
                "project_name": heading or "",
                "project_quote": heading_excerpt or "",
                "details": details,
            }
            guarded, review = validate_semantics({"findings": [proposed]}, text)
            if review:
                job.checkpoint = {
                    **job.checkpoint,
                    "validation_policy_version": VALIDATION_POLICY_VERSION,
                    "review": [*job.checkpoint.get("review", []), *review],
                }
            if not guarded["findings"]:
                continue
            validated = guarded["findings"][0]
            validated_quote = validated["quote"]
            validated_excerpt = excerpt
            if validated_quote != quote:
                position = text.find(validated_quote)
                validated_excerpt = add_excerpt(
                    source,
                    validated_quote,
                    {"char_start": position, "char_end": position + len(validated_quote)},
                )
            assertion = create_assertion(
                candidate=resume.candidate,
                extraction_job=job,
                signal=signals[key],
                project=project,
                finding=validated["finding"],
                origin="candidate_claim",
                status="unverified",
                evidence=(
                    [validated_excerpt, add_excerpt(source, heading_excerpt)]
                    if heading_excerpt
                    else [validated_excerpt]
                ),
                **assertion_fields(validated["details"]),
                needs_verification=(
                    "Confirm personal contribution, project context, dates and production use."
                ),
                reason=f"Automatic local extraction {VERSION}; source resume v{resume.version}",
            )
            for measurement in measurements(validated_quote):
                EngineeringMeasurement.objects.create(assertion=assertion, **measurement)
            count += 1
        if count > 150:
            raise EngineeringInputLimit()
    return "completed", count


def process_next_job():
    if not enabled():
        return False
    # Extraction is bounded and local. Holding the row lock makes publication atomic,
    # with no stranded lease or partial evidence if the worker exits unexpectedly.
    with transaction.atomic():
        job = (
            EngineeringExtractionJob.objects.select_for_update()
            .filter(
                state__in=["queued", "retry"],
                available_at__lte=timezone.now(),
                extractor_version=VERSION,
            )
            .order_by("id")
            .first()
        )
        if job is None:
            return False
        job.attempts += 1
        try:
            with transaction.atomic():
                state, count = _extract(job)
            job.state = state
            job.findings_count = count
            job.completed_at = timezone.now()
            job.error_code = ""
        except EngineeringInputLimit:
            job.state = "failed"
            job.error_code = "engineering_input_limit"
            job.completed_at = timezone.now()
        except Exception:
            # Exception messages can contain private data. Keep only a stable code.
            job.state = "failed" if job.attempts >= 3 else "retry"
            job.error_code = "engineering_extraction_failed"
            job.available_at = timezone.now() + timedelta(seconds=30 * job.attempts)
            logger.warning("engineering_extraction_failed job_id=%s", job.pk)
        job.save()
    return True


@receiver(pre_delete, sender=Resume, dispatch_uid="retire_untouched_local_findings")
def retire_untouched_local_findings(sender, instance, **kwargs):
    """Retire untouched local drafts; retain assessments, edits and correction context."""
    from .models import EngineeringAssertion, EngineeringSource

    drafts = EngineeringAssertion.objects.filter(
        extraction_job__resume=instance,
        revision=1,
        status="unverified",
        history__reason__startswith="Automatic local extraction ",
    ).prefetch_related("evidence__source")
    for assertion in drafts:
        corrected = EngineeringSource.objects.filter(
            candidate_id=instance.candidate_id,
            title=f"Candidate correction to assertion {assertion.pk}",
        ).exists()
        if not corrected and all(
            evidence.source.resume_id == instance.pk for evidence in assertion.evidence.all()
        ):
            assertion.delete()
