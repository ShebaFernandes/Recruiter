"""Grounded prompt interpretation with explicit clarification of unsupported clauses."""

import re
from copy import deepcopy

from django.core.exceptions import ValidationError

from .intelligence_search import Conditions, interpret
from .models import EngineeringSignal
from .prompt_conditions import Condition

TECHNOLOGIES = [
    "JavaScript",
    "TypeScript",
    "Java",
    "Golang",
    "Go",
    "Python",
    "Rust",
    "C++",
    "C#",
    "Kotlin",
    "Swift",
    "Flutter",
    "React Native",
    "React",
    "Angular",
    "Vue",
    "Node.js",
    "Django",
    "FastAPI",
    "Kafka",
    "Kubernetes",
    "Docker",
    "Terraform",
    "AWS",
    "Azure",
    "GCP",
    "PostgreSQL",
    "Redis",
    "PyTorch",
    "TensorFlow",
    ".NET",
    "SQL",
    "MongoDB",
    "Spark",
    "Scala",
    "Ruby",
    "PHP",
]
DOMAIN_PATTERNS = {
    "backend": r"backend|back.end",
    "frontend": r"frontend|front.end",
    "mobile": r"mobile|android|ios",
    "ai_ml": r"\bai\b|machine learning|deep learning|\bml\b",
    "data_science": r"data scien",
    "devops_sre": r"devops|\bsre\b|site reliability",
}
SOFT = re.compile(r"prefer|nice.to.have|bonus|optional|ideally|acceptable|okay|\bok\b", re.I)
HARD = re.compile(r"must|required|mandatory|only|at least|minimum|maximum|under|below", re.I)
ACTION = re.compile(
    r"\b(built|build|solved|solve|handled|handle|scaled|scale|reduced|reduce|improved|improve|debugged|designed|owned|kept|prevented|migrated|made|optimized|optimised|operated|deployed)\b",
    re.I,
)


def condition(field, value):
    return {"field": field, "value": value}


def soft(criteria, main, alternatives=(), label="Preference"):
    criteria["preferences"].append(
        {"preferred": main, "alternatives": list(alternatives), "label": label[:300]}
    )


def parse_prompt(query):
    criteria = interpret(query)
    criteria.update(
        required_skills=[], required_any=[], preferences=[], excluded=[], problem_query=""
    )
    # A Kafka keyword is a stack constraint, not evidence of architecture ownership.
    if not re.search(r"event.driven|consumers|idempotency|retry|retries|ordering", query, re.I):
        criteria["signals"] = [
            k for k in criteria["signals"] if k != "backend-event-driven-architecture"
        ]
    questions = []
    notes = []
    semantic = []
    preferred = []
    acceptable = []
    mandatory_skills = []
    clauses = [
        c.strip(" .")
        for c in re.split(r"[,;\n]|\.(?=\s+[A-Z])|\b(?:with|who|that)\b|(?=\bmust\b)", query)
        if c.strip(" .")
    ]
    catalog = list(EngineeringSignal.objects.all())
    for index, clause in enumerate(clauses):
        lower = clause.lower()
        is_soft = bool(SOFT.search(clause))
        skills = [
            tech
            for tech in TECHNOLOGIES
            if re.search(r"(?<![a-z0-9])" + re.escape(tech) + r"(?![a-z0-9])", clause, re.I)
        ]
        if "JavaScript" in skills:
            skills = [s for s in skills if s != "Java"]
        if "React Native" in skills:
            skills = [s for s in skills if s != "React"]
        fields = []
        domains = [d for d, pattern in DOMAIN_PATTERNS.items() if re.search(pattern, lower)]
        for domain in domains:
            fields.append(condition("domain", domain))
        local = interpret(clause)
        for field in ["location", "work_preference", "max_salary_lpa", "notice_period_days"]:
            if local.get(field) not in (None, ""):
                fields.append(condition(field, local[field]))
        if local.get("min_experience") is not None and local.get("max_experience") is not None:
            fields.append(
                condition("experience", f"{local['min_experience']}-{local['max_experience']}")
            )
        elif local.get("min_experience") is not None:
            fields.append(condition("min_experience", local["min_experience"]))
        elif local.get("max_experience") is not None:
            fields.append(condition("max_experience", local["max_experience"]))
        if re.search(r"up to\s+(\d+(?:\.\d+)?)\s*(?:years?|yrs?)", lower):
            fields = [
                f
                for f in fields
                if f["field"] not in {"min_experience", "max_experience", "experience"}
            ]
            value = re.search(r"up to\s+(\d+(?:\.\d+)?)", lower)[1]
            fields.append(condition("max_experience", value))
            criteria["min_experience"] = None
            criteria["max_experience"] = value
        between = re.search(
            r"between\s+(\d+(?:\.\d+)?)\s+and\s+(\d+(?:\.\d+)?)\s*(?:years?|yrs?)", lower
        )
        if between:
            fields = [
                f
                for f in fields
                if f["field"] not in {"experience", "min_experience", "max_experience"}
            ]
            fields.append(condition("experience", f"{between[1]}-{between[2]}"))
            if not is_soft:
                criteria["min_experience"] = between[1]
                criteria["max_experience"] = between[2]
        bounds = list(
            re.finditer(
                (
                    r"(at least|no less than|minimum|more than|over|under|less than|"
                    r"not more than|no more than|up to|at most|maximum)"
                    r"\s+(\d+(?:\.\d+)?)\s*(?:years?|yrs?)"
                ),
                lower,
            )
        )
        if bounds:
            from decimal import Decimal

            fields = [
                f
                for f in fields
                if f["field"] not in {"experience", "min_experience", "max_experience"}
            ]
            for bound in bounds:
                upper = bound[1] in {
                    "under",
                    "less than",
                    "up to",
                    "at most",
                    "maximum",
                    "not more than",
                    "no more than",
                }
                number = Decimal(bound[2])
                if bound[1] in {"under", "less than"}:
                    number -= Decimal("0.1")
                if bound[1] in {"over", "more than"}:
                    number += Decimal("0.1")
                field = "max_experience" if upper else "min_experience"
                fields.append(condition(field, str(number)))
                if not is_soft:
                    criteria[field] = str(number)
            if (
                not is_soft
                and any(f["field"] == "max_experience" for f in fields)
                and not any(f["field"] == "min_experience" for f in fields)
            ):
                criteria["min_experience"] = None
        if re.search(r"not required|not mandatory|not preferred", lower):
            notes.append(clause + ": explicitly optional; no preference inferred.")
            continue
        negative = bool(re.search(r"\b(?:exclude|excluding|without|no)\b", lower))
        if negative and skills:
            criteria["excluded"] += [condition("skill", s) for s in skills]
        elif skills:
            if is_soft:
                if "acceptable" in lower or re.search(r"\bokay\b", lower):
                    acceptable.extend(skills)
                else:
                    preferred.extend(skills)
            elif re.search(r"\bor\b", lower) and len(skills) > 1:
                criteria["required_any"].append(
                    {
                        "options": [condition("skill", s) for s in skills],
                        "label": "At least one required technology: " + " or ".join(skills),
                    }
                )
            else:
                mandatory_skills.extend(skills)
        if not any(f["field"] == "location" for f in fields):
            city = next(
                (
                    city
                    for city in [
                        "Bengaluru",
                        "Bangalore",
                        "Hyderabad",
                        "Pune",
                        "Mumbai",
                        "Delhi",
                        "Chennai",
                    ]
                    if re.search(r"\b" + city + r"\b", clause, re.I)
                ),
                None,
            )
            if city:
                city = "Bengaluru" if city == "Bangalore" else city
                fields.append(condition("location", city))
                if not is_soft:
                    criteria["location"] = city
        role = (
            re.search(r"\b(senior|staff|principal|junior)\b", clause, re.I)
            if not ACTION.search(clause)
            else None
        )
        if role:
            fields.append(condition("role", role[1].title()))
            if negative:
                criteria["excluded"].append(condition("role", role[1].title()))
            elif not is_soft:
                criteria["role"] = role[1].title()
        named_signals = [
            s.key
            for s in catalog
            if s.label.lower() in lower
            and not (s.label.lower() == "security" and "clearance" in lower)
        ]
        if "security clearance" in lower:
            criteria["signals"] = [key for key in criteria["signals"] if key != "backend-security"]
        if is_soft and skills and fields:
            questions.append(
                {
                    "id": f"scope-{index}",
                    "kind": "preference_scope",
                    "fields": fields,
                    "skills": skills,
                    "text": f"Which parts are optional in “{clause}”?",
                    "choices": [
                        {"value": "skills_only", "label": "Only the technologies are preferences"},
                        {"value": "all_optional", "label": "Everything in this clause is optional"},
                        {"value": "all_required", "label": "All listed conditions are mandatory"},
                    ],
                }
            )

        if is_soft:
            for field in fields:
                if field["field"] == "domain":
                    criteria["domain"] = ""
                elif field["field"] == "experience":
                    criteria["min_experience"] = None
                    criteria["max_experience"] = None
                elif field["field"] in {
                    "min_experience",
                    "max_experience",
                    "max_salary_lpa",
                    "notice_period_days",
                }:
                    criteria[field["field"]] = None
                else:
                    criteria[field["field"]] = ""
                soft(criteria, field, label=clause)
            for key in named_signals:
                criteria["signals"] = [s for s in criteria["signals"] if s != key]
                soft(criteria, condition("signal", key), label=clause)
        elif re.search(r"\bor\b", lower) and len(fields) > 1:
            criteria["required_any"].append({"options": fields, "label": clause})
            for field in fields:
                if field["field"] == "domain":
                    criteria["domain"] = ""
                elif field["field"] == "experience":
                    criteria["min_experience"] = None
                    criteria["max_experience"] = None
                elif field["field"] in {
                    "min_experience",
                    "max_experience",
                    "max_salary_lpa",
                    "notice_period_days",
                }:
                    criteria[field["field"]] = None
                else:
                    criteria[field["field"]] = ""
        elif len(domains) > 1:
            criteria["domain"] = ""
            criteria["required_any"] += [
                {"options": [condition("domain", d)], "label": d + " domain required"}
                for d in domains
            ]
        if ACTION.search(clause) and not negative:
            semantic.append(clause)
        # Never silently discard an unfamiliar mandatory constraint.
        recognized = bool(
            skills
            or fields
            or named_signals
            or local.get("min_events_per_day") is not None
            or local.get("recent_months")
            or re.search(r"from scratch|0.to.1|architecture decisions", lower)
        )
        residual = lower
        for skill in skills:
            residual = re.sub(re.escape(skill.lower()), " ", residual)
        residual = re.sub(
            r"\b(find|engineers?|developers?|candidates?|people|please|and|or|must|have|know|required|mandatory|only|preferred|prefer|acceptable|optional|nice|to|a|an|the|be|using|experience|in)\b",
            " ",
            residual,
        )
        unsupported = not recognized and not ACTION.search(clause) and bool(residual.strip())
        if HARD.search(clause) and not recognized:
            unsupported = True
        if (
            recognized
            and skills
            and not fields
            and not ACTION.search(clause)
            and local.get("min_events_per_day") is None
            and not local.get("recent_months")
        ):
            remainder = re.sub(
                r"\b(strong|skills?|proficient|expert|senior|junior|years?|yrs?|at|least|most|no|exclude|excluding|without|not|bonus|okay|ok)\b",
                " ",
                residual,
            )
            if re.sub(r"[\s.:(\)\-+0-9]", "", remainder):
                unsupported = True
        if unsupported:
            questions.append(
                {
                    "id": f"clause-{index}",
                    "kind": "unmapped",
                    "text": f"How should this requirement be applied: “{clause}”?",
                    "clause": clause,
                    "choices": [
                        {"value": "mandatory", "label": "Mandatory structured condition"},
                        {"value": "preference", "label": "Optional ranking preference"},
                        {"value": "semantic", "label": "Match engineering evidence by meaning"},
                        {"value": "omit", "label": "Remove this condition"},
                    ],
                }
            )
    criteria["required_skills"] = list(dict.fromkeys(mandatory_skills))
    if preferred or acceptable:
        # Preserve legacy editable technology inputs as the canonical preference group.
        criteria["preferred"] = preferred[0].lower() if preferred else ""
        criteria["alternative"] = ", ".join(value.lower() for value in acceptable)
        for extra in preferred[1:]:
            soft(criteria, condition("skill", extra), label=extra + " preferred")

    for skill in mandatory_skills:
        if acceptable and (not preferred or skill.casefold() in {s.casefold() for s in preferred}):
            questions.append(
                {
                    "id": "skill-alternative-" + skill.lower(),
                    "kind": "skill_conflict",
                    "primary": skill,
                    "alternatives": acceptable,
                    "text": f"Is {skill} mandatory, or can an acceptable alternative satisfy it?",
                    "choices": [
                        {"value": "primary", "label": f"Require {skill}"},
                        {"value": "either", "label": f"Allow {skill} or " + ", ".join(acceptable)},
                        {"value": "optional", "label": "Treat these technologies as preferences"},
                    ],
                }
            )
    if re.search(r"\bstrong\b", query, re.I):
        questions.append(
            {
                "id": "evidence-strength",
                "kind": "strength",
                "text": "What evidence standard should “strong” require?",
                "choices": [
                    {"value": "supported", "label": "Source-supported evidence"},
                    {"value": "recruiter_assessed", "label": "Recruiter-assessed evidence"},
                    {"value": "verified", "label": "Verified evidence"},
                ],
            }
        )
    if criteria.get("min_experience") is not None and criteria.get("max_experience") is not None:
        from decimal import Decimal

        if Decimal(str(criteria["min_experience"])) > Decimal(str(criteria["max_experience"])):
            questions.append(
                {
                    "id": "experience-conflict",
                    "kind": "experience_conflict",
                    "text": (
                        "The experience conditions conflict. "
                        "What total-experience range should apply?"
                    ),
                    "choices": [
                        {
                            "value": "correct_range",
                            "label": "Enter the corrected total-experience range",
                        },
                        {"value": "remove_range", "label": "Remove the experience constraint"},
                    ],
                }
            )
    criteria["problem_query"] = "; ".join(semantic)[:4000]
    return criteria, questions, notes


def resolve_question(intent, question_id, choice, provided_condition=None):
    criteria = deepcopy(intent.criteria)
    question = next((q for q in intent.questions if q["id"] == question_id), None)
    if not question or question_id in {a["question_id"] for a in intent.answers}:
        raise ValidationError("This clarification is missing or already answered.")
    if choice not in {c["value"] for c in question["choices"]}:
        raise ValidationError("Choose one of the available clarification answers.")
    if question["kind"] == "skill_conflict":
        primary = question["primary"]
        if choice != "primary":
            criteria["required_skills"] = [
                s for s in criteria["required_skills"] if s.lower() != primary.lower()
            ]
        if choice == "either":
            criteria["required_any"].append(
                {
                    "options": [
                        condition("skill", s) for s in [primary] + question["alternatives"]
                    ],
                    "label": "Mandatory technology alternatives",
                }
            )
        criteria["preferred"] = primary
        criteria["alternative"] = ", ".join(question["alternatives"])
    elif question["kind"] == "preference_scope":
        if choice in {"skills_only", "all_required"}:
            criteria["required_any"] += [
                {
                    "options": [f],
                    "label": question["clause"][:300] if "clause" in question else question["text"],
                }
                for f in question["fields"]
            ]
        if choice == "all_required":
            criteria["required_skills"] = list(
                dict.fromkeys(criteria["required_skills"] + question["skills"])
            )
    elif question["kind"] == "experience_conflict":
        criteria["min_experience"] = None
        criteria["max_experience"] = None
        if choice == "correct_range":
            serializer = Condition(data=provided_condition or {})
            if not serializer.is_valid() or serializer.validated_data["field"] != "experience":
                raise ValidationError("Provide a valid total-experience range such as 5-8.")
            low, high = serializer.validated_data["value"].split("-")
            criteria["min_experience"] = low
            criteria["max_experience"] = high
    elif question["kind"] == "strength":
        criteria["minimum_status"] = choice
    elif choice in {"mandatory", "preference"}:
        serializer = Condition(data=provided_condition or {})
        if not serializer.is_valid():
            raise ValidationError("Choose a supported condition field and valid value.")
        rule = serializer.validated_data
        if choice == "mandatory":
            criteria["required_any"].append({"options": [rule], "label": question["clause"][:300]})
        else:
            soft(criteria, rule, label=question["clause"])
    elif choice == "semantic":
        criteria["problem_query"] = "; ".join(
            filter(None, [criteria.get("problem_query", ""), question["clause"]])
        )[:4000]
    if not any(
        q["id"] not in {a["question_id"] for a in intent.answers} | {question_id}
        for q in intent.questions
    ):
        serializer = Conditions(data=criteria)
        if not serializer.is_valid():
            raise ValidationError(
                "The resulting conditions conflict. Review the filters before continuing."
            )
    intent.criteria = criteria
    intent.answers = [
        *intent.answers,
        {"question_id": question_id, "choice": choice, "condition": provided_condition},
    ]
    intent.revision += 1
    intent.save(update_fields=["criteria", "answers", "revision"])


def intent_data(intent):
    answered = {a["question_id"] for a in intent.answers}
    pending = [q for q in intent.questions if q["id"] not in answered]
    return {
        "intent_id": intent.pk,
        "revision": intent.revision,
        "criteria": intent.criteria,
        "questions": pending,
        "answers": intent.answers,
        "ready": not pending,
        "notice": (
            "Mandatory filters run before ranking. Preferences and acceptable alternatives "
            "are optional unless shown in a mandatory group. "
            "Review every condition before searching."
        ),
    }
