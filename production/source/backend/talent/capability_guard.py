"""Bounded necessary-evidence checks; withheld output is unknown, never a negative verdict."""

import re
from copy import deepcopy

from .backend_evidence_guard import unsupported_backend_reason

# These checks cannot certify semantics. They reject known unsupported equivalences.
REQUIRED = {
    "backend-distributed-systems": (
        r"replicat|partition|consisten|quorum|consensus|distributed transaction|"
        r"fault.toleran|distributed (?:system|lock|coordination)"
    ),
    "data_science-causal-inference": (
        r"causal|treatment effect|difference.in.differences|propensity|"
        r"instrumental variable|regression discontinuity"
    ),
    "data_science-forecasting-depth": r"forecast|time.series|backtest|arima|prophet",
    "mobile-performance-engineering": (
        r"latency|startup|memory|battery|frame|profil|cpu|jank|performance|throughput"
    ),
    "mobile-app-ownership": r"\bapp\b|application|owned.{0,25}mobile",
    "mobile-crash-stability-engineering": r"crash|\banr|stability|device.specific (?:bug|failure)",
    "backend-concurrency-engineering": (
        r"lock|mutex|semaphore|race condition|concurren|"
        r"parallel|thread|async|compare.and.swap"
    ),
    "ai_ml-inference-engineering": (
        r"batch|quantiz|quantis|model serv|inference serv|kv.cache|prefill|"
        r"decod|inference (?:latency|throughput|profil)"
    ),
    "ai_ml-production-deployment": (
        r"production|paying customers|live (?:users|"
        r"customers|endpoint|traffic)"
    ),
    "ai_ml-research-implementation": (
        r"implement|reproduc|re.creat|"
        r"custom (?:algorithm|architecture)"
    ),
    "universal-production-depth": (
        r"production|pilot|proof.of.concept|\bpoc\b|prototype|"
        r"live.{0,35}(?:service|customer|request|traffic)"
    ),
    "universal-0-to-1-builder": (
        r"from scratch|blank repository|new repository|"
        r"first (?:product|release|version)|0.to.1|zero.to.one"
    ),
}
# Backend P0 necessary evidence. These terms do not establish correctness by themselves.
REQUIRED.update(
    {
        "universal-problem-complexity": (
            r"complex|difficult|challeng|hard problem|conflicting constraints"
        ),
        "universal-scale-built": (
            r"\d[\d,.]*\s*(?:m|k|million|billion)?\s*(?:concurrent\s+)?(?:events?|requests?|transactions?|"
            r"users?|records?|jobs?|tasks?|workloads?|nodes?|services?|GB|TB|tokens?|images?|samples?)"
        ),
        "universal-system-evolution": (
            r"refactor|migrat|redesign|moderni[sz]|upgrad|rearchitect|"
            r"evolv|scal.{0,40}existing|existing.{0,40}scal"
        ),
        "universal-cross-functional-ownership": (
            r"product|customer|designer|sales|business|"
            r"stakeholder"
        ),
        "universal-team-leadership": (
            r"(?:led|managed|hired|mentored).{0,35}(?:team|engineer|"
            r"people)|direct reports"
        ),
        "universal-engineering-breadth": (
            r"cross.stack|full.stack|generalist|specialist|"
            r"across.{0,30}(?:stack|layer)|frontend.{0,50}backend|backend.{0,50}frontend"
        ),
        "backend-event-driven-architecture": (
            r"consumer|producer|publish|subscrib|event.driven|message queue|event stream|"
            r"dead.letter|idempotenc|ordering"
        ),
        "universal-engineering-quality": (
            r"test|coverage|maintainab|secur|code review|code quality|technical debt|"
            r"lint|refactor|static analys|(?:wrote|added|implemented).{0,60}\bassertions?\b"
        ),
        "universal-end-to-end-ownership": (
            r"end.to.end|design.{0,100}deploy|deploy.{0,100}monitor"
        ),
        "universal-failure-recovery": (
            r"recover|restor|root.cause|incident response|failover|reconcil|retr(?:y|ies)"
        ),
        "backend-backend-system-ownership": r"\bown(?:ed|ership)?\b|responsib|accountab",
        "universal-architecture-decisions": (
            r"\bdesign(?:ed)?\b|architect|chose|decid|defined|specified|versioned|trade.?off|"
            r"authored.{0,40}(?:contracts|interface specification)"
        ),
        "backend-architecture-trade-offs": r"trade.?off|chose|instead|rather than|versus|\bvs\b",
        "backend-system-scale": (
            r"\d[\d,.]*\s*(?:m|k|million|billion)?\s*(?:concurrent\s+)?(?:events?|requests?|"
            r"transactions?|users?|workloads?)"
        ),
        "backend-performance-engineering": (
            r"latency|throughput|profil|memory|cpu|optimi[sz]|performance|"
            r"p\d{2}"
        ),
        "universal-performance-optimisation": (
            r"reduc|improv|optimi[sz]|faster|latency|throughput|"
            r"profil"
        ),
        "backend-production-debugging": (
            r"debug|diagnos|root.cause|investigat|resolved|fixed|traced|identified|error logs"
        ),
        "universal-production-debugging": (
            r"debug|diagnos|root.cause|investigat|resolved|fixed|traced|identified|error logs"
        ),
        "universal-technical-leadership": (
            r"mentor|design review|technical direction|standards|"
            r"led.{0,30}(?:engineer|technical|architect)"
        ),
        "universal-constraints-solved": (
            r"budget|deadline|limited|constraint|under.{0,20}(?:cost|time|"
            r"resource)"
        ),
    }
)

for key in (
    "backend-0-to-1-backend-architecture",
    "frontend-0-to-1-frontend-development",
    "mobile-0-to-1-app-development",
):
    REQUIRED[key] = REQUIRED["universal-0-to-1-builder"]

ACTION = re.compile(
    r"\b(?:implemented|built|designed|developed|integrated|deployed|served|trained|fine.tuned|"
    r"operated|own|owns|owned|led|authored|created|reproduced|optimized|optimised|debugged|configured|"
    r"evaluated|analyzed|analysed|instrumented|wrote|maintained|kept|diagnosed|fixed|"
    r"resolved|restored|reduced|improved|increased|processed|handled|mitigated|scaled|"
    r"chose|defined|specified|versioned|ran|measured|conducted|profiled|added|introduced|"
    r"traced|identified|replaced|tested|validated|used)\b",
    re.I,
)
EXPOSURE = re.compile(r"\bonly (?:observed|shadowed|reviewed (?:the )?documentation)\b", re.I)
DENIAL_CLAUSE = re.compile(
    r"\b(?:did not|didn.t|never|have not|haven.t|was not|wasn.t)\b[^.!?\n;]*",
    re.I,
)


def guard_capabilities(data, source):
    result = deepcopy(data)
    accepted, review = [], []
    for row in result.get("findings", []):
        quote = row.get("quote", "")
        if not quote or quote not in source:
            accepted.append(row)  # Source validation rejects fabricated quotes separately.
            continue
        remaining = DENIAL_CLAUSE.sub("", quote)
        reason = unsupported_backend_reason(row, source)
        if (
            not reason
            and (EXPOSURE.search(quote) or DENIAL_CLAUSE.search(quote))
            and not ACTION.search(remaining)
        ):
            reason = "no_supported_implementation_in_denied_or_exposure_only_excerpt"
        key = row.get("signal_key", "")
        domain_key = key.startswith(
            ("frontend-", "mobile-", "ai_ml-", "data_science-", "devops_sre-")
        )
        if not reason and domain_key:
            if re.search(
                r"\b(?:our|the) (?:company|team|group)|\bwe\b", remaining, re.I
            ) and not re.search(r"\bI\b|personally", remaining):
                reason = "company_or_team_context_without_personal_work"
            elif re.match(
                r"\s*(?:skills|technologies|tech stack|tools)\s*:", remaining, re.I
            ) and not ACTION.search(remaining):
                reason = "technology_or_exposure_without_engineering_action"
        if not reason and key == "frontend-frontend-architecture":
            from .backend_evidence_guard import PERSONAL_DESIGN

            if not PERSONAL_DESIGN.search(remaining) or not re.search(
                r"application|modul|state management|application structure|architect|boundar",
                remaining,
                re.I,
            ):
                reason = "implementation_does_not_establish_frontend_architecture"
        if not reason and key == "ai_ml-production-deployment":
            from .backend_evidence_guard import maturity_evidence

            maturity = maturity_evidence(quote)
            if not maturity or maturity[0] not in {"production", "large_scale"}:
                reason = "nonproduction_model_work_is_not_production_deployment"
        if (
            not reason
            and key == "data_science-model-evaluation"
            and not re.search(
                r"model|classifier|regress(?:ion|or)|forecast|predict|ranking|cluster",
                remaining,
                re.I,
            )
        ):
            reason = "experiment_evaluation_does_not_establish_model_evaluation"
        if (
            not reason
            and key == "data_science-problem-formulation"
            and not re.search(
                r"business question|business problem|hypothes|formulat|"
                r"converted|translat|objective",
                remaining,
                re.I,
            )
        ):
            reason = "clarify_problem_formulation_beyond_running_experiment"
        if not reason and key.startswith("backend-") and not ACTION.search(remaining):
            reason = "technology_or_exposure_without_engineering_action"
        if (
            not reason
            and re.search(r"\b(?:entire|whole|complete) backend\b", row.get("finding", ""), re.I)
            and not re.search(r"\b(?:entire|whole|complete) backend\b", quote, re.I)
        ):
            reason = "unsupported_whole_backend_scope"
        if (
            not reason
            and re.search(r"\b(?:I|personally)\b", row.get("finding", ""))
            and re.search(r"\b(?:team|we)\b", quote, re.I)
            and not re.search(r"\b(?:I|personally)\b", quote)
        ):
            reason = "team_evidence_cannot_establish_individual_contribution"
        if (
            not reason
            and key in {"backend-production-debugging", "universal-production-debugging"}
            and not re.search(r"production|outage|incident", quote, re.I)
        ):
            reason = "debugging_without_production_context"
        if (
            not reason
            and key == "backend-0-to-1-backend-architecture"
            and not re.search(r"design|architect|chose|decid", quote, re.I)
        ):
            reason = "from_scratch_implementation_is_not_architecture_design"
        if (
            not reason
            and key == "backend-distributed-systems"
            and re.search(r"partition", quote, re.I)
            and not re.search(
                r"distributed|replicat|consisten|quorum|consensus|cross.node|"
                r"multiple (?:nodes|machines|servers)|Kafka|broker|shard|cluster",
                quote,
                re.I,
            )
        ):
            reason = "clarify_distributed_topology_or_behavior"
        if (
            not reason
            and key in {"universal-scale-built", "backend-system-scale"}
            and re.search(r"\bprocessed\b", quote, re.I)
            and not re.search(
                r"built|operated|designed|service|system|pipeline|consumer|backend|"
                r"cluster|queue|API|server",
                quote,
                re.I,
            )
        ):
            reason = "clarify_system_and_role_for_numeric_workload"
        if (
            not reason
            and re.search(
                r"\bI only (?:observed|shadowed|reviewed.{0,25}documentation)", quote, re.I
            )
            and not re.search(
                r"\bI (?:personally )?(?:built|implemented|designed|operated|debugged|deployed)",
                remaining,
                re.I,
            )
        ):
            reason = "personal_exposure_cannot_adopt_team_achievement"
        if (
            not reason
            and key == "universal-architecture-decisions"
            and re.search(r"\b(?:helped|assisted|supported|contributed)\b", quote, re.I)
            and not re.search(
                r"\bI (?:personally )?(?:designed|chose|decided|defined|specified|versioned)\b",
                remaining,
                re.I,
            )
        ):
            reason = "clarify_personal_design_decision"
        if (
            not reason
            and key in {"universal-ownership-depth", "universal-technical-depth-vs-exposure"}
            and re.search(r"\b(?:helped|assisted|supported|contributed)\b", quote, re.I)
            and not ACTION.search(remaining)
        ):
            reason = "clarify_actual_personal_contribution"
        if (
            not reason
            and key == "universal-recent-hands-on-experience"
            and not re.search(r"\b(?:19|20)\d{2}\b", quote)
        ):
            reason = "clarify_when_hands_on_work_was_demonstrated"
        if (
            not reason
            and key == "universal-failure-recovery"
            and not re.search(
                r"recover|restor|root.cause|incident|outage|failover|reconcil", quote, re.I
            )
        ):
            reason = "clarify_failure_recovery_context"
        if not reason and key == "universal-measurable-impact":
            from .engineering_details import measurements

            if not list(measurements(quote)):
                reason = "quantified_outcome_not_established"
        if (
            not reason
            and key == "backend-concurrency-engineering"
            and not re.search(
                r"lock|mutex|semaphore|race|thread|async|atomic|compare.and.swap|"
                r"isolation|backpressure|worker|schedul|parallel",
                quote,
                re.I,
            )
        ):
            reason = "clarify_concurrency_mechanism_not_only_concurrent_load"
        if not reason and key in {
            "universal-architecture-decisions",
            "universal-ownership-depth",
            "universal-technical-depth-vs-exposure",
        }:
            personal_action = (
                r"\bI (?:personally )?(?:designed|chose|decided|defined|specified|versioned)\b"
                if key == "universal-architecture-decisions"
                else r"\bI (?:personally )?(?:built|implemented|designed|chose|decided|operated)\b"
            )
            for match in re.finditer(re.escape(quote), source):
                left = max(source.rfind(mark, 0, match.start()) for mark in ".!?\n") + 1
                endings = [source.find(mark, match.end()) for mark in ".!?\n"]
                right = min((end for end in endings if end >= 0), default=len(source))
                context = source[left:right]
                if re.search(
                    r"\bI (?:helped|assisted|supported|contributed)\b", context, re.I
                ) and not re.search(
                    personal_action,
                    context,
                    re.I,
                ):
                    reason = "clarify_actual_personal_contribution"
                    break
        if (
            not reason
            and key == "backend-event-driven-architecture"
            and not re.search(
                r"Kafka|SQS|NATS|RabbitMQ|queue|message|publish|subscrib|event.driven|event.stream|"
                r"ordering|idempotenc|dead.letter|redeliver|retr(?:y|ies)",
                quote,
                re.I,
            )
        ):
            reason = "clarify_event_transport_or_processing_mechanism"
        if not reason and key == "universal-domain-depth" and not ACTION.search(remaining):
            reason = "clarify_meaningful_engineering_work_in_domain"
        if (
            not reason
            and key in {"universal-domain-depth", "universal-technical-depth-vs-exposure"}
            and not re.search(
                r"built|implemented|designed|operated|debugged|diagnosed|fixed|deployed|"
                r"profiled|optimized|optimised|reduced|wrote|created|configured|integrated|ran|measured|"
                r"conducted|added|introduced|traced|identified|replaced|used|tested|chose|defined|specified|versioned",
                quote,
                re.I,
            )
        ):
            reason = "clarify_technical_work_beyond_responsibility_claim"
        if (
            not reason
            and key == "backend-performance-engineering"
            and re.search(r"memory leak", quote, re.I)
            and not re.search(
                r"profil|optimi[sz]|latency|throughput|\bcpu\b|"
                r"memory (?:usage|footprint)|heap (?:usage|allocation)",
                quote,
                re.I,
            )
        ):
            reason = "clarify_performance_work_beyond_memory_leak_debugging"
        pattern = REQUIRED.get(key)
        if not reason and pattern and not re.search(pattern, quote, re.I):
            reason = "missing_capability_specific_evidence"
        if reason:
            review.append({"reason": reason, "finding": row})
        else:
            accepted.append(row)
    result["findings"] = accepted
    return result, review
