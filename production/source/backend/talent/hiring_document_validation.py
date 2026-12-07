"""Conservative local document checks; never send enquiry files to external AI."""
import re

from rest_framework import serializers

RESUME_MESSAGE = (
    "This looks like a resume, not a Job Description.\n"
    "This section is for companies looking to hire. "
    "If you're looking for a job, please visit our Opportunities page."
)


def looks_like_resume(text):
    text = text.lower()[:100_000]
    # PDF typography can extract section titles as "E D U C A T I O N".
    # Join only runs of single letters, keeping ordinary words intact.
    text = re.sub(
        r"(?<!\w)(?:[a-z][ \t]+){3,}[a-z](?!\w)",
        lambda match: re.sub(r"[ \t]+", "", match.group()),
        text,
    )
    headings = sum(bool(re.search(pattern, text, re.M)) for pattern in (
        r"^\s*(?:(?:work|professional|employment)\s*)?(?:experience|history)\s*[:\n]",
        r"^\s*(?:education|academic qualifications)\s*[:\n]",
        r"^\s*(?:technical\s*skills|skills|certifications|personal projects)\s*[:\n]",
    ))
    explicit = bool(re.search(r"\b(?:curriculum vitae|resume|résumé)\b", text[:1500]))
    contact = bool(re.search(r"[\w.+-]+@[\w.-]+\.[a-z]{2,}", text))
    hiring = bool(re.search(
        r"\b(?:we are hiring|we.re hiring|we are looking for|the ideal candidate|"
        r"about the role|key responsibilities|job description)\b", text
    ))
    return not hiring and contact and (headings >= 3 or (explicit and headings >= 2))


def validate_hiring_document(uploaded):
    from .services import extract_text

    try:
        text = extract_text(uploaded, uploaded.name)
    except Exception as error:
        raise serializers.ValidationError(
            "We could not read this file. Upload a readable PDF or DOCX Job Description."
        ) from error
    finally:
        uploaded.seek(0)
    if looks_like_resume(text):
        raise serializers.ValidationError(RESUME_MESSAGE)
    if not re.search(
        r"\b(?:job description|responsibilities|qualifications|requirements|"
        r"about the role|we are hiring|we.re hiring|we are looking for)\b", text.lower()
    ):
        raise serializers.ValidationError(
            "Upload a Job Description describing the role and its requirements."
        )
    return uploaded
