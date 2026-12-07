"""Synthetic Gemini evaluation helpers. No worker settings or extraction rules are changed."""

import fcntl
import hashlib
import json
import os
import time
from datetime import datetime
from decimal import ROUND_CEILING, Decimal
from pathlib import Path
from zoneinfo import ZoneInfo


class EvaluationStopped(Exception):
    pass


def checksum(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def baseline():
    from .engineering_ai import INSTRUCTIONS, SCHEMA, VERSION
    from .engineering_contract import CONTRACT_VERSION, VALIDATION_POLICY_VERSION, catalog_digest

    return {
        "pipeline": VERSION,
        "contract": CONTRACT_VERSION,
        "validator": VALIDATION_POLICY_VERSION,
        "catalog_digest": catalog_digest(),
        "prompt_sha256": checksum(INSTRUCTIONS),
        "schema_sha256": checksum(SCHEMA),
        "implementation_sha256": hashlib.sha256(
            b"".join(
                (Path(__file__).parent / name).read_bytes()
                for name in (
                    "engineering_ai.py",
                    "engineering_prompt.py",
                    "engineering_contract.py",
                    "backend_evidence_guard.py",
                    "capability_guard.py",
                    "ownership_guard.py",
                    "engineering_source_context.py",
                    "engineering_projects.py",
                    "ai_providers.py",
                    "gemini_evaluation.py",
                )
            )
        ).hexdigest(),
    }


def build_requests(cases, config):
    from .engineering_ai import INSTRUCTIONS, extraction_schema
    from .engineering_projects import project_sections
    from .intelligence_catalog import catalog_rows

    catalog = {r["key"]: r["label"] for r in catalog_rows()}
    schema = extraction_schema(catalog)
    schema["properties"]["findings"]["items"]["properties"]["details"]["required"] = []
    requests = []
    for case in cases:
        sections = project_sections(case["text"])
        for index, text in enumerate(sections):
            payload = {
                "document_text": text,
                "signal_catalog": catalog,
                "section_index": index + 1,
                "section_count": len(sections),
            }
            instructions = (
                INSTRUCTIONS
                + "\nExtract only this section. Do not borrow evidence from another section."
            )
            serialized = json.dumps(payload, ensure_ascii=False)
            reserved_input = len((serialized + instructions + json.dumps(schema)).encode()) + 1024
            if len(serialized) + len(instructions) > config["max_input_chars"]:
                raise EvaluationStopped("Input character limit.")
            if reserved_input > config["max_reserved_input_tokens"]:
                raise EvaluationStopped("Input reservation limit.")
            requests.append(
                {
                    "case_id": case["id"],
                    "section_index": index,
                    "instructions": instructions,
                    "payload": payload,
                    "schema": schema,
                    "reserved_input": reserved_input,
                }
            )
    if len(requests) != config["planned_requests"]:
        raise EvaluationStopped("Section count changed; review the evaluation plan.")
    return requests


def usage_data(result, rates):
    """Keep thinking separate; cached tokens are a subset of total input."""
    values = [
        result.input_tokens,
        result.visible_output_tokens,
        result.thinking_tokens,
        result.cached_input_tokens,
    ]
    if any(type(v) is not int or v < 0 for v in values) or values[3] > values[0]:
        raise EvaluationStopped("Missing or invalid provider token accounting.")
    incoming, visible, thinking, cached = values
    if incoming == 0 or result.output_tokens != visible + thinking:
        raise EvaluationStopped("Unconfirmed or inconsistent provider token accounting.")
    cost = (
        Decimal(incoming - cached) * Decimal(rates["input"])
        + Decimal(cached) * Decimal(rates["cached_input"])
        + Decimal(visible + thinking) * Decimal(rates["output"])
    ) / Decimal(1000000)
    return {
        "input_tokens": incoming,
        "visible_output_tokens": visible,
        "thinking_tokens": thinking,
        "cached_input_tokens": cached,
        "calculated_cost_usd": str(cost.quantize(Decimal(".000001"), rounding=ROUND_CEILING)),
        "billing_status": "usage_calculated_not_invoice_reconciled",
        "model_version": result.model_version,
        "request_id": result.request_id,
        "latency_ms": result.latency_ms,
    }


class EvaluationLedger:
    """One private, exclusively locked run. Reservations never disappear on failures."""

    def __init__(self, path, config, identity):
        self.path, self.config, self.identity = Path(path), config, identity

    def __enter__(self):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.path.parent.is_symlink() or self.path.parent.stat().st_mode & 0o077:
            raise EvaluationStopped("Evaluation directory must be private.")
        try:
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            new = True
        except FileExistsError:
            fd, new = os.open(self.path, os.O_RDWR | os.O_NOFOLLOW), False
        self.file = os.fdopen(fd, "r+")
        try:
            if os.fstat(fd).st_mode & 0o077:
                raise EvaluationStopped("Ledger must be private.")
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.state = (
                {"identity": self.identity, "attempts": []} if new else json.load(self.file)
            )
            if self.state["identity"] != self.identity:
                raise EvaluationStopped("Ledger belongs to a different approved evaluation.")
            self._save()
            return self
        except BaseException:
            self.file.close()
            raise

    def __exit__(self, *_):
        self.file.close()

    def _save(self):
        self.file.seek(0)
        json.dump(self.state, self.file, sort_keys=True)
        self.file.truncate()
        self.file.flush()
        os.fsync(self.file.fileno())

    def reserve(self, request, *, retry=False, now=None):
        c, rows = self.config, self.state["attempts"]
        if sum(r.get("failed", False) for r in rows) >= c["max_errors"]:
            raise EvaluationStopped("Error threshold reached.")
        if any("failed" not in r for r in rows):
            raise EvaluationStopped("Unresolved prior request; reconcile before continuing.")
        if len(rows) >= c["max_requests"]:
            raise EvaluationStopped("Request cap reached.")
        same = [r for r in rows if r["case_id"] == request["case_id"]]
        if len(same) >= c["max_requests_per_resume"]:
            raise EvaluationStopped("Per-resume request cap reached.")
        prior = [r for r in same if r["section_index"] == request["section_index"]]
        if prior and not retry:
            raise EvaluationStopped("Duplicate section request.")
        if retry and (
            len(prior) != 1
            or not prior[0].get("retryable")
            or sum(r["retry"] for r in rows) >= c["max_retry_requests"]
            or any(r["retry"] for r in same)
        ):
            raise EvaluationStopped("Retry not permitted.")
        if not prior and retry:
            raise EvaluationStopped("Cannot retry an unattempted section.")
        if request["reserved_input"] > c["max_reserved_input_tokens"]:
            raise EvaluationStopped("Input reservation limit.")
        reserve = (
            Decimal(request["reserved_input"]) * Decimal(c["rates"]["input"])
            + Decimal(c["max_output_tokens"]) * Decimal(c["rates"]["output"])
        ) / 1000000
        reserve = reserve.quantize(Decimal(".000001"), rounding=ROUND_CEILING)
        now = now or datetime.now(ZoneInfo("Asia/Kolkata"))
        day, month = now.date().isoformat(), now.strftime("%Y-%m")
        for field, limit in [
            (None, "evaluation_cap_usd"),
            ("day", "daily_cap_usd"),
            ("month", "monthly_cap_usd"),
        ]:
            total = sum(
                (
                    Decimal(r["reservation_usd"])
                    for r in rows
                    if not field or r[field] == (day if field == "day" else month)
                ),
                Decimal(0),
            )
            if total + reserve > Decimal(c[limit]):
                raise EvaluationStopped("Spending reservation cap reached.")
        rows.append(
            {
                "case_id": request["case_id"],
                "section_index": request["section_index"],
                "retry": retry,
                "day": day,
                "month": month,
                "reservation_usd": str(reserve),
            }
        )
        self._save()  # Durable BEFORE HTTP; unknown/timeout charges remain fully reserved.
        return len(rows) - 1

    def finish(self, index, *, usage=None, error=None, retryable=False):
        row = self.state["attempts"][index]
        row.update(failed=bool(error), retryable=bool(error and retryable))
        if usage:
            row["usage"] = usage
        if error:
            row["error_category"] = error  # Category only, never exception text or document.
        self._save()


def validate_approval(config, suite, approval):
    identity = checksum({"config": config, "suite": suite, "baseline": baseline()})
    if (
        approval.get("live_authorized") is not True
        or approval.get("reference_approved") is not True
        or approval.get("identity") != identity
        or not approval.get("reviewer")
        or not approval.get("approval_date")
    ):
        raise EvaluationStopped("Explicit dataset, spending and live-request approval required.")
    return identity


def run_evaluation(suite, config, provider, ledger):
    """Sequential synthetic engineering-only evaluation; no application records involved."""
    from django.core.exceptions import ValidationError

    from .ai_providers import AIProviderError
    from .engineering_ai import ground_proposal, validate_proposal
    from .engineering_contract import validate_semantics

    requests = build_requests(suite["cases"], config)
    results = []
    for case in suite["cases"]:
        raw, grounded, withheld = [], [], []
        for request in [r for r in requests if r["case_id"] == case["id"]]:
            for retry in (False, True):
                index = ledger.reserve(request, retry=retry)
                started = time.monotonic()
                try:
                    response = provider.generate(
                        request["instructions"],
                        request["payload"],
                        request["schema"],
                        "engineering_achievements",
                    )
                    ledger.state["attempts"][index]["response"] = response.data
                    ledger._save()
                    usage = usage_data(response, config["rates"])
                    usage["latency_ms"] = int((time.monotonic() - started) * 1000)
                except AIProviderError as exc:
                    retryable = (
                        exc.kind in {"timeout", "rate_limited"}
                        or exc.kind == "unavailable"
                        and exc.http_status
                        and 500 <= exc.http_status < 600
                    )
                    failure_usage = (
                        usage_data(exc, config["rates"]) if exc.usage_confirmed else None
                    )
                    ledger.finish(
                        index, usage=failure_usage, error=exc.kind, retryable=bool(retryable)
                    )
                    if retry or not retryable or (exc.retry_after or 0) > 30:
                        raise EvaluationStopped("Provider failed; review required.") from None
                    time.sleep(max(1, exc.retry_after or 1))
                    continue
                except EvaluationStopped:
                    ledger.finish(index, error="unconfirmed_usage")
                    raise
                ledger.finish(index, usage=usage)
                data = response.data
                raw.extend(data.get("findings", []))
                try:
                    part = ground_proposal(
                        data, request["payload"]["document_text"], review=withheld
                    )
                    validate_proposal(
                        part,
                        request["payload"]["document_text"],
                        catalog_keys=request["payload"]["signal_catalog"],
                    )
                    part = ground_proposal(part, case["text"], review=withheld)
                    validate_proposal(
                        part, case["text"], catalog_keys=request["payload"]["signal_catalog"]
                    )
                    grounded.extend(part["findings"])
                except (ValidationError, TypeError, KeyError):
                    withheld.append({"reason": "invalid_structure_or_source", "proposal": data})
                    raise EvaluationStopped(
                        "Malformed or ungrounded response; review required."
                    ) from None
                break
        accepted, semantic_review = validate_semantics({"findings": grounded}, case["text"])
        withheld.extend(semantic_review)
        results.append(
            {
                "id": case["id"],
                "raw": raw,
                "accepted": accepted["findings"],
                "withheld": withheld,
                "raw_scores": score(case, raw),
                "final_scores": score(case, accepted["findings"]),
                "attribution_review": (
                    "Compare each quote/project/contribution to approved reference; "
                    "employer and dates unknown unless explicit."
                ),
            }
        )
    totals = {}
    for kind in ("raw_scores", "final_scores"):
        values = {
            k: sum(r[kind][k] for r in results) for k in ("tp", "fp", "fn", "withheld_accepted")
        }
        tp, fp, fn, unresolved = (values[k] for k in ("tp", "fp", "fn", "withheld_accepted"))
        totals[kind] = {
            **values,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "conservative_precision": tp / (tp + fp + unresolved) if tp + fp + unresolved else None,
        }
    return {
        "provider": "gemini",
        "model": config["model"],
        "baseline": baseline(),
        "reference_sha256": checksum(suite),
        "cases": results,
        "totals": totals,
        "scope": (
            "User-reviewed synthetic excerpt support, not independently verified "
            "competence or general accuracy."
        ),
        "attempts": ledger.state["attempts"],
        "token_totals": {
            key: sum(r.get("usage", {}).get(key, 0) for r in ledger.state["attempts"])
            for key in (
                "input_tokens",
                "visible_output_tokens",
                "thinking_tokens",
                "cached_input_tokens",
                "latency_ms",
            )
        },
        "usage_calculated_cost_usd": str(
            sum(
                (
                    Decimal(r.get("usage", {}).get("calculated_cost_usd", "0"))
                    for r in ledger.state["attempts"]
                ),
                Decimal(0),
            )
        ),
        "unknown_usage_requests": sum("usage" not in r for r in ledger.state["attempts"]),
    }


def score(case, findings):
    labels = {r.get("signal_key") for r in findings}
    expected, withheld = set(case["expected"]), set(case.get("ambiguous", []))
    return {
        "tp": len(labels & expected),
        "fp": len(labels - expected - withheld),
        "fn": len(expected - labels),
        "withheld_accepted": len(labels & withheld),
        "false_positive_labels": sorted(labels - expected - withheld, key=str),
        "false_negative_labels": sorted(expected - labels),
        "withheld_accepted_labels": sorted(labels & withheld),
    }
