"""Pure display projections. Original answers, extraction, search and matching stay unchanged."""

import re

from django.utils.html import format_html, format_html_join

from .resume_fields import ALIASES, TECHNOLOGIES, extract_education, skill_value

ROLE_SKILLS = [
    (
        r"front.?end|full.?stack|web developer",
        "React|TypeScript|JavaScript|Next.js|Angular|Vue.js|HTML|CSS|Accessibility|"
        "Redux|Node.js|GraphQL",
    ),
    (
        r"back.?end|full.?stack|software|platform|engineer|developer",
        "Python|Java|Go|Node.js|TypeScript|C#|.NET|SQL|PostgreSQL|MySQL|Redis|"
        "Microservices|Distributed Systems|System Design|REST APIs|Django|FastAPI|"
        "Spring Boot|Docker|AWS|Kafka|Ruby on Rails|React",
    ),
    (
        r"machine learning|\bml\b|\bai\b|artificial intelligence|genai",
        "Python|Machine Learning|Deep Learning|Large Language Models|RAG|"
        "Natural Language Processing|PyTorch|TensorFlow|LangChain|SQL|scikit-learn|"
        "Computer Vision|MLOps",
    ),
    (
        r"data scientist|data scien|analyst|analytics",
        "SQL|Python|Statistics|Machine Learning|A/B Testing|Pandas|NumPy|Power BI|"
        "Tableau|Microsoft Excel|Spark",
    ),
    (
        r"data engineer|data platform",
        "SQL|Python|Spark|Kafka|Airflow|dbt|ETL|Snowflake|Databricks|AWS|Google Cloud Platform",
    ),
    (
        r"devops|\bsre\b|cloud|infrastructure",
        "Kubernetes|Docker|AWS|Terraform|CI/CD|Linux|Python|Google Cloud Platform|"
        "Azure|Ansible|Prometheus|Grafana",
    ),
    (
        r"product|growth",
        "Product Strategy|Product Management|User Acquisition|Product Growth|SQL|"
        "A/B Testing|Funnel Analytics|Retention|Monetisation|User Research|Mixpanel|"
        "Amplitude|CleverTap|Firebase|Roadmapping",
    ),
    (
        r"human resources|\bhr\b|hrbp|recruit|talent|people partner",
        "Talent Acquisition|Recruitment|HR Business Partnering|Employee Relations|"
        "Talent Management|Performance Management|Employee Engagement|HRIS|Workday|"
        "Payroll|Compensation and Benefits|Stakeholder Management",
    ),
    (
        r"sales|business development|\bgtm\b|account executive",
        "Enterprise Sales|Business Development|Sales Strategy|Pipeline Management|"
        "Negotiation|CRM|Salesforce|HubSpot|Account Management|Go-to-Market Strategy",
    ),
    (
        r"\bdesign(?:er)?\b|\bux\b|\bui\b",
        "User Research|UX Design|UI Design|Figma|Prototyping|Interaction Design|"
        "Design Systems|Usability Testing|Accessibility",
    ),
    (
        r"mobile|android|ios|flutter",
        "Kotlin|Swift|Flutter|Dart|React Native|Android|iOS|Java|Jetpack Compose",
    ),
    (
        r"security|cyber|\bgrc\b",
        "Application Security|Cloud Security|IAM|Threat Modelling|"
        "Security Architecture|Risk Management|ISO 27001|SOC 2|Python|AWS",
    ),
]
EXTRA_ALIASES = {
    "golang": "Go",
    "node js": "Node.js",
    "react native": "React Native",
    "aws": "AWS",
    "amazon web services": "AWS",
    "gcp": "Google Cloud Platform",
    "a/b testing": "A/B Testing",
    "ab testing": "A/B Testing",
    "monetization": "Monetisation",
    "postgres": "PostgreSQL",
    "vue": "Vue.js",
    "hrbp": "HR Business Partnering",
    "talent acquisition": "Talent Acquisition",
    "rest api": "REST APIs",
    "rest apis": "REST APIs",
    "system design": "System Design",
}
CANONICAL = {}
for label in sorted(TECHNOLOGIES, key=lambda v: (v.islower(), v)):
    CANONICAL.setdefault(label.casefold(), label)
for label in [part for _, values in ROLE_SKILLS for part in values.split("|")]:
    CANONICAL[label.casefold()] = label
CANONICAL.update(
    {key: EXTRA_ALIASES.get(value.casefold(), value) for key, value in ALIASES.items()}
)
CANONICAL.update(EXTRA_ALIASES)
NOISE = re.compile(
    r"(?i)^(?:accuracy|precision|recall|f1(?:[-_ ]score)?|roc[-_ ]?auc|auc|bleu|rouge|"
    r"rmse|mae|mse|r[-_ ]squared|confusion matrix|evaluation metrics?|"
    r"extracurriculars?|relevant coursework|"
    r"visual studio code|vs code|vscode|notepad\+\+|ms word|microsoft word|tmux)$"
)


def originals(values):
    if not isinstance(values, list):
        return [str(values)] if values else []
    return [str(value) for value in values if value is not None and str(value).strip()]


def canonical_skill(value):
    accepted = skill_value(value)
    return CANONICAL.get(accepted.casefold(), accepted) if accepted else None


def top_skills(
    values, designation="", applied_role="", strongest=(), applied_skills=(),
    *, limit=6, cv_skills=(), experience_text="",
):
    """Rank only saved skills, using role and CV evidence without adding new values."""
    seen, candidates = set(), []
    for original in originals(values):
        for part in re.split(r"[,;|\n](?![^()]*\))", original):
            label = canonical_skill(part.strip())
            if not label or NOISE.fullmatch(label) or label.casefold() in seen:
                continue
            if re.search(r"https?://|www\.|[<>@]|\d\s*%|[()]", label, re.I):
                continue
            seen.add(label.casefold())
            candidates.append(label)
    scores = {}
    matched_role = False
    for text, weight in [(designation, 30), (applied_role, 65)]:
        matches = [
            (index, pattern, ordered)
            for index, (pattern, ordered) in enumerate(ROLE_SKILLS)
            if re.search(pattern, text or "", re.I)
        ]
        for index, pattern, ordered in matches:
            if index == 1 and len(matches) > 1 and not re.search(r"full.?stack", text or "", re.I):
                continue
            if re.search(pattern, text or "", re.I):
                matched_role = True
                for index, label in enumerate(ordered.split("|")):
                    key = canonical_skill(label).casefold()
                    scores[key] = max(scores.get(key, 0), weight + max(1, 24 - index))
    direct = {canonical_skill(s).casefold() for s in applied_skills if canonical_skill(s)}
    preferred = {canonical_skill(s).casefold() for s in strongest if canonical_skill(s)}
    evidenced = {canonical_skill(s).casefold() for s in cv_skills if canonical_skill(s)}
    experience = (experience_text or "")[:12000]
    in_experience = {
        label.casefold() for label in candidates
        if re.search(r"(?<!\w)" + re.escape(label) + r"(?!\w)", experience, re.I)
    }
    eligible = [
        label
        for label in candidates
        if not matched_role or label.casefold() in scores or label.casefold() in direct
        or label.casefold() in evidenced or label.casefold() in in_experience
    ]
    return sorted(
        eligible,
        key=lambda label: (
            -(
                scores.get(label.casefold(), 0)
                + (90 if label.casefold() in direct else 0)
                + (5 if label.casefold() in preferred else 0)
                + (12 if label.casefold() in evidenced else 0)
                + (24 if label.casefold() in in_experience else 0)
            )
        ),
    )[:limit]


def qualification_rank(degree):
    if re.search(
        r"(?i)high school|secondary|class\s*(?:x|\d+)|gcse|a-level|\b(?:ssc|hsc|cbse)\b", degree
    ):
        return 0
    for rank, pattern in [
        (6, r"ph\.?\s?d|doctor|dphil|edd|pharmd"),
        (5, r"master|\bm\.?\s?(?:tech|sc|eng|com|e|res|phil)\b|\b(?:mba|mca|ms|llm)\b"),
        (4, r"post.?graduate|\b(?:pgdm|pgdip|pgd|pgcert)\b"),
        (3, r"bachelor|\bb\.?\s?(?:tech|sc|eng|com|e|a)\b|\b(?:bca|bba|llb|mbbs|bds)\b"),
        (2, r"diploma|associate|\b(?:hnd|hnc)\b"),
    ]:
        if re.search(pattern, degree, re.I):
            return rank
    return 1


def clean_institution(value):
    value = re.split(
        r"(?i)\b(?:cgpa|gpa|percentage|grade|marks|graduated|graduation)\b|\b(?:19|20)\d{2}\b",
        value,
    )[0]
    value = re.sub(r"\s*\([^)]*\d[^)]*\)", "", value).strip(" ,|·–—-:;")
    if re.search(r"(?i)high school|secondary|\b(?:cbse|icse|ssc|hsc)\b", value):
        return ""
    if not re.search(
        r"(?i)\b(?:university|college|institute|polytechnic|IIT|IIIT|NIT|IIM|BITS)\b"
        r"|school of (?:business|management|engineering)",
        value,
    ):
        return ""
    return value if len(value) <= 180 and not re.search(r"https?://|@", value) else ""


def institution_summary(values, extracted=None):
    full = "\n".join(originals(values))
    if not full:
        return ""
    # Split only presentation delimiters. This parser is local and cannot call AI.
    text = re.sub(r"\s*[|·]\s*|\s+[–—]\s+|,\s*", "\n", full)
    parsed_records, _ = extract_education("Education\n" + text)
    records = [row for row in parsed_records if row.get("ongoing") is not True]
    cached = (extracted or {}).get("_hybrid_fields") or {}
    cached = cached if isinstance(cached, dict) else {}
    for row in cached.get("education") or []:
        if (
            isinstance(row, dict)
            and row.get("institution")
            and row.get("degree")
            and row["institution"].casefold() in full.casefold()
            and row["degree"].casefold() in full.casefold()
            and row.get("ongoing") is not True
        ):
            records.append(row)
    if parsed_records and not records:
        return ""
    if records:
        highest = max(qualification_rank(row["degree"]) for row in records)
        if highest <= 0:
            return ""
        highest_rows = [row for row in records if qualification_rank(row["degree"]) == highest]
        dated = [row for row in highest_rows if row.get("graduation_year")]
        if dated:
            latest = max(int(row["graduation_year"]) for row in dated)
            highest_rows = [row for row in dated if int(row["graduation_year"]) == latest]
        institutions = list(
            dict.fromkeys(clean_institution(row.get("institution") or "") for row in highest_rows)
        )
        return institutions[0] if len(institutions) == 1 else ""
    institutions = list(
        dict.fromkeys(filter(None, (clean_institution(v) for v in text.splitlines())))
    )
    return institutions[0] if len(institutions) == 1 else ""


def compact_column(
    values,
    *,
    kind,
    designation="",
    applied_role="",
    strongest=(),
    applied_skills=(),
    extracted=None,
    max_skills=6,
    cv_skills=(),
    experience_text="",
):
    full = originals(values)
    if not full:
        return ""
    if kind == "skills":
        summary = top_skills(
            full, designation, applied_role, strongest, applied_skills,
            limit=max_skills, cv_skills=cv_skills, experience_text=experience_text,
        )
        content = format_html_join(
            "", '<span class="sheet-skill" title="{}">{}</span>', [(item, item) for item in summary]
        )
        preview = (
            format_html('<div class="sheet-skill-summary">{}</div>', content)
            if summary
            else format_html('<span class="sheet-summary-muted">{}</span>', "—")
        )
    else:
        institution = institution_summary(full, extracted)
        preview = format_html(
            '<div class="sheet-institution-summary" title="{}">{}</div>',
            institution,
            institution,
        )
    items = format_html_join("", "<li data-sheet-original-item>{}</li>", [(v,) for v in full])
    return format_html(
        '<div class="sheet-compact-values">{}'
        '<template class="sheet-original-details"><ul>{}</ul></template></div>',
        preview,
        items,
    )
