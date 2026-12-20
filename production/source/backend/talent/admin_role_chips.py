"""Read-only role navigation using saved titles and applied job titles."""

import re
from urllib.parse import urlencode

from django.db.models import Q

# Labels mirror the public Opportunities role navigation. Match only role evidence,
# not incidental resume/skill keywords or private career preferences.
ROLE_GROUPS = (
    (
        "engineering",
        "Engineering",
        r"engineer|developer|architect|devops|\m(SRE|SDET|QA)\M",
        (
            ("backend", "Backend", r"back[ -]?end"),
            (
                "frontend-mobile",
                "Frontend/Mobile",
                r"front[ -]?end|\mUI engineer|mobile|\m(iOS|android|flutter)\M|react native",
            ),
            ("full-stack", "Full Stack", r"full[ -]?stack"),
            (
                "devops-sre",
                "DevOps/SRE",
                r"devops|\mSRE\M|site reliability|infrastructure architect",
            ),
            (
                "sdet-qa",
                "SDET/QA",
                r"\m(QA|SDET)\M|quality assurance|test automation|software test",
            ),
            (
                "deployment-solution",
                "Deployment/Solution",
                r"deployment|solutions? engineer|solutions? architect|implementation engineer",
            ),
            ("security", "Security", r"security"),
            ("data", "Data", r"\mdata\M"),
        ),
    ),
    (
        "ai-ml",
        "AI & ML",
        (
            r"\m(AI|ML|LLM|NLP|MLOps)\M|artificial intelligence|machine learning|"
            r"deep learning|data scient|applied scient|computer vision"
        ),
        (
            ("ai-engineer", "AI Engineer", r"\mAI\M|artificial intelligence"),
            ("ml-engineer", "ML Engineer", r"\mML\M|machine learning"),
            ("deep-learning", "Deep Learning Engineer", r"deep learning"),
            ("applied-scientist", "Applied Scientist", r"applied scient"),
            ("data-scientist", "Data Scientist", r"data scient"),
            ("voice-ai", "Voice AI Engineer", r"voice|speech"),
            ("computer-vision", "Computer Vision Engineer", r"computer vision"),
            ("mlops", "MLOps Engineer", r"\mMLOps\M"),
            ("ai-evals", "AI Evals Engineer", r"\mAI\M.*eval|eval.*\mAI\M"),
            ("document-ai", "OCR/Document AI Engineer", r"\mOCR\M|document.*\mAI\M"),
        ),
    ),
    (
        "product-design",
        "Product & Design",
        (
            r"product manager|technical pm|product design|"
            r"product analyst|product lead|\m(UX|UI) designer"
        ),
        (
            ("product-manager", "Product Manager", r"product manager"),
            ("technical-pm", "Technical PM", r"technical pm|technical product manager"),
            ("ai-product-manager", "AI Product Manager", r"\mAI\M.*product|product.*\mAI\M"),
            ("product-designer", "Product Designer", r"product design|\m(UX|UI) designer"),
            ("product-analyst", "Product Analyst", r"product analyst"),
            ("product-lead", "Product Lead", r"product lead|head of product|chief product"),
        ),
    ),
    (
        "business-gtm",
        "Business & GTM",
        (
            r"sales|business development|growth|marketing|customer success|partnership|"
            r"strategy|finance|accountant|company secretary|\m(GTM|CA|CS)\M"
        ),
        (
            ("enterprise-sales", "Enterprise Sales", r"enterprise.*sales|sales"),
            ("business-development", "Business Development", r"business development"),
            ("growth", "Growth", r"growth"),
            ("marketing", "Marketing", r"marketing"),
            ("customer-success", "Customer Success", r"customer success"),
            ("partnerships", "Partnerships", r"partnership"),
            ("strategy", "Strategy", r"strategy|strategic"),
            ("finance", "Finance", r"finance|financial"),
            ("ca", "CA", r"\mCA\M|chartered accountant"),
            ("cs", "CS", r"\mCS\M|company secretary"),
        ),
    ),
    (
        "founding",
        "Founding & 0→1",
        r"founding|founder|entrepreneur|early engineering lead",
        (
            ("founding-engineer", "Founding Engineer", r"founding.*engineer"),
            ("founding-ai-ml", "Founding AI/ML Engineer", r"founding.*\m(AI|ML)\M"),
            ("founding-product", "Founding Product", r"founding.*product"),
            ("founding-gtm", "Founding GTM", r"founding.*(gtm|sales|growth|marketing|business)"),
            ("early-engineering-leader", "Early Engineering Leader", r"early engineering lead"),
            ("ex-founder", "Ex-Founder / Entrepreneurial Operator", r"founder|entrepreneur"),
        ),
    ),
    (
        "leadership",
        "Leadership",
        (
            r"\m(CTO|CEO|CFO|COO|CPO|VP|SVP|AVP|EM)\M|director|chief|"
            r"head|engineering manager|product lead|business lead"
        ),
        (
            ("engineering-manager", "Engineering Manager", r"engineering manager|\mEM\M"),
            ("senior-em", "Senior EM", r"senior.*(engineering manager|\mEM\M)"),
            (
                "engineering-director",
                "Director of Engineering",
                r"director.*engineering|engineering.*director",
            ),
            (
                "vp-engineering",
                "VP Engineering",
                r"\mVP\M.*engineering|vice president.*engineering",
            ),
            ("cto", "CTO", r"\mCTO\M|chief technology"),
            ("product-leader", "Product Leader", r"product lead|head of product|chief product"),
            ("business-leader", "Business Leader", r"business lead|business head|chief business"),
            ("country-head", "India/Country Head", r"(india|country).*head|head.*(india|country)"),
            ("functional-heads", "Functional Heads", r"\mhead\M"),
        ),
    ),
)
GROUPS = {item[0]: item for item in ROLE_GROUPS}


def role_pattern(group, specialty=""):
    selected = GROUPS.get(group)
    if not selected:
        return None
    if not specialty:
        return "|".join(
            f"(?:{pattern})" for pattern in [selected[2], *(item[2] for item in selected[3])]
        )
    if group != "engineering":
        return None
    return next((item[2] for item in selected[3] if item[0] == specialty), None)


def filter_roles(queryset, group, specialty=""):
    if not group and not specialty:
        return queryset
    pattern = role_pattern(group, specialty)
    if pattern is None:
        return queryset.none()
    from .models import OpportunityApplication
    from .opportunity_catalog import all_opportunity_titles

    def evidence(pattern):
        # PostgreSQL uses \m/\M for word boundaries; Python uses \b.
        compiled = re.compile(pattern.replace(r"\m", r"\b").replace(r"\M", r"\b"), re.I)
        jobs = [key for key, title in all_opportunity_titles().items() if compiled.search(title)]
        applicants = OpportunityApplication.objects.filter(opportunity_id__in=jobs).values(
            "candidate_id"
        )
        return (
            Q(headline__iregex=pattern)
            | Q(talent_network_role__iregex=pattern)
            | Q(pk__in=applicants)
        )

    return queryset.filter(evidence(pattern))


def role_chip_context(request):
    group = request.GET.get("role_group", "")
    specialty = request.GET.get("role_specialty", "")

    def url(selected_group, selected_specialty=""):
        values = [
            (key, value)
            for key, items in request.GET.lists()
            for value in items
            if key not in {"role_group", "role_specialty", "p", "e"}
        ]
        if selected_group:
            values.append(("role_group", selected_group))
        if selected_specialty:
            values.append(("role_specialty", selected_specialty))
        return "?" + urlencode(values)

    return {
        "admin_role_groups": [
            {"label": label, "active": key == group, "url": url("" if key == group else key)}
            for key, label, _, _ in ROLE_GROUPS
        ],
        "admin_role_specialties": [
            {
                "label": label,
                "active": key == specialty,
                "url": url(group, "" if key == specialty else key),
            }
            for key, label, _ in (GROUPS[group][3] if group == "engineering" else ())
        ],
        "admin_role_label": GROUPS.get(group, ("", "", "", ()))[1],
    }
