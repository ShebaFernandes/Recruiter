"""Synthetic legal publication fixture for the production release suite."""
import hashlib

from talent import legal


def published_legal_settings(tmp_path):
    privacy = "ENTER Candidate Privacy Policy v1.0\nEffective 2026-10-22."
    terms = "ENTER Candidate Terms of Use v1.0\nEffective 2026-10-22."
    (tmp_path / "PRIVACY_POLICY_PUBLICATION.txt").write_text(
        "PUBLICATION STATUS: APPROVED\n"
        f"PROPOSED PUBLIC COPY\n{privacy}\nEND OF PROPOSED PUBLIC COPY\n"
    )
    (tmp_path / "TERMS_PUBLICATION.txt").write_text(
        "PUBLICATION STATUS: APPROVED\n"
        f"PROPOSED PUBLIC COPY\n{terms}\nEND OF PROPOSED PUBLIC COPY\n"
    )
    privacy = f"{privacy}\n"
    terms = f"{terms}\n"
    age = "I confirm that I am at least 18 years old."
    submission = (
        "I confirm that I have reviewed my profile and ask ENTER to save it as submitted. "
        "Recruiter access is currently disabled. ENTER will ask for my separate, explicit "
        "permission before sharing my profile or resume with approved recruiters."
    )
    return {
        "LEGAL_CONTENT_APPROVED": True,
        "LEGAL_WORKFLOW_PREVIEW": False,
        "LEGAL_DOCUMENT_ROOT": tmp_path,
        "LEGAL_EFFECTIVE_DATE": "2026-10-22",
        "LEGAL_PRIVACY_SHA256": hashlib.sha256(privacy.encode()).hexdigest(),
        "LEGAL_TERMS_SHA256": hashlib.sha256(terms.encode()).hexdigest(),
        "LEGAL_AGE_SHA256": hashlib.sha256(age.encode()).hexdigest(),
        "LEGAL_SUBMISSION_SHA256": hashlib.sha256(submission.encode()).hexdigest(),
        "CANDIDATE_REGISTRATION_COUNTRIES": {"IN"},
    }


def acceptance(*purposes):
    result = {}
    for purpose in purposes:
        result[f"{purpose}_accepted"] = True
        result[f"{purpose}_version"] = legal.documents()[purpose]["version"]
    return result
