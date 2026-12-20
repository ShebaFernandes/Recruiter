"""Display-only published titles; parity with the website is regression-tested."""

OPPORTUNITY_TITLES = {
    "lead-product-manager-consumer": "Lead Product Manager — Consumer",
    "lead-product-manager-consumer-healthtech": "Lead Product Manager — Consumer Healthtech",
    "ai-product-manager-agentic-ai": "AI Product Manager — Agentic AI",
    "product-manager-internal-tools-ai-platform": "Product Manager — Internal Tools & AI Platform",
    "product-manager-ai-products": "Product Manager — AI Products",
    "lead-product-manager-b2b-growth": "Lead Product Manager — B2B Growth",
    "senior-product-designer-b2c": "Senior Product Designer — B2C",
    "senior-product-designer-b2b-saas": "Senior Product Designer — B2B / SaaS",
    "product-designer-ai-products": "Product Designer — AI Products",
    "founding-backend-engineer": "Founding Backend Engineer",
    "founding-full-stack-engineer": "Founding Full Stack Engineer",
    "senior-engineering-manager-ai-ml": "Senior Engineering Manager — AI / ML",
    "director-of-engineering-ai-platform": "Director Of Engineering — AI Platform",
    "vp-engineering-enterprise-ai": "VP Engineering — Enterprise AI",
    "head-of-data-ai-lending": "Head Of Data & AI — Lending",
    "engineering-manager-enterprise-saas": "Engineering Manager — Enterprise SaaS",
    "ai-ml-engineer": "AI / ML Engineer",
    "deep-learning-engineer": "Deep Learning Engineer",
    "ml-engineer-voice-ai": "ML Engineer — Voice AI",
    "voice-ai-engineer": "Voice AI Engineer",
    "ai-ml-engineer-speech-models": "AI / ML Engineer — Speech Models",
    "data-scientist": "Data Scientist",
    "lead-data-scientist-recommendations": "Lead Data Scientist — Recommendations",
    "founding-ai-evals-engineer": "Founding AI Evals Engineer",
    "ai-evaluation-engineer-healthtech": "AI Evaluation Engineer — Healthtech",
    "backend-engineer": "Backend Engineer",
    "senior-backend-engineer": "Senior Backend Engineer",
    "frontend-engineer-sde-iii": "Frontend Engineer – SDE III",
    "mobile-engineer-flutter": "Mobile Engineer – Flutter",
    "senior-sre-devops-engineer": "Senior SRE / DevOps Engineer",
    "backend-engineer-java-distributed-systems": "Backend Engineer",
    "mobile-platform-engineer-react-native-ios": "Mobile Platform Engineer — React Native & iOS",
    "devops-lead-cloud-infrastructure": "Lead DevOps Engineer",
    "security-engineer-application-cloud-ai": "Security Engineer — Application, Cloud & AI",
    "product-manager-ai-powered-experiences": "Product Manager — AI-Powered Experiences",
    "enterprise-sales-b2b-technology": "Enterprise Sales — B2B Technology",
    "backend-engineer-python-distributed-systems": "Software Development Engineer II",
    "senior-ai-product-designer-ux-ui": "Senior AI Product Designer — UX/UI",
    "head-of-growth": "Head of Growth",
    "vp-of-engineering-ai": "VP of Engineering — Document AI",
    "ml-engineer-signal-processing-sensor-fusion": (
        "ML Engineer — Signal Processing & Sensor Fusion"
    ),
    "ml-lead-signal-processing-edge-ml": "Machine Learning Lead",
    "full-stack-engineer-ruby-on-rails-react": "Full-Stack Engineer",
    "enterprise-sales-leader": "Enterprise Sales Leader",
    "cyber-grc-lead": "Cyber GRC Lead",
}

# Use the same reviewed publication snapshot as applications, matching and job alerts.
from .candidate_discovery import source_catalog  # noqa: E402

OPPORTUNITY_TITLES.update({role['id']: role['title'] for role in source_catalog()})


def opportunity_title(reference):
    if reference in OPPORTUNITY_TITLES:
        return OPPORTUNITY_TITLES[reference]
    from .models import OpportunityPosting
    row = OpportunityPosting.objects.filter(reference=reference).first()
    return (row.published or row.draft).get("title", reference) if row else reference


def all_opportunity_titles():
    from .models import OpportunityPosting
    return {**OPPORTUNITY_TITLES, **{row.reference: row.published["title"] for row in
            OpportunityPosting.objects.filter(published__isnull=False)}}
