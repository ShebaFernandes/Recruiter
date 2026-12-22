"""Real release evidence, read-only checks; no candidate or database fixture."""

import hashlib
import json

import pytest
from django.conf import settings
from django.test import override_settings
from django.utils import timezone
from talent import google_signup
from talent.signup_readiness import google_signup_ready


def _old_approval_settings():
    root = settings.BASE_DIR.parent
    approval = root / "review/google-signup-v1.6-no-notice/PRODUCTION_APPROVAL.json"
    return {
        "APP_ENV": "production",
        "LEGAL_CONTENT_APPROVED": True,
        "LEGAL_WORKFLOW_PREVIEW": False,
        "LEGAL_DOCUMENT_ROOT": str(root / "deploy"),
        "LEGAL_EFFECTIVE_DATE": "2026-11-18",
        "LEGAL_RESUME_SERVICE_APPROVED": False,
        "LEGAL_RESUME_AI_APPROVED": False,
        "GOOGLE_SIGNUP_AUTOCREATE_ENABLED": True,
        "GOOGLE_SIGNUP_NO_NOTICE_ENABLED": True,
        "CANDIDATE_SIMPLE_SIGNUP_ENABLED": False,
        "GOOGLE_SIGNUP_APPROVAL_FILE": str(approval),
        "GOOGLE_SIGNUP_APPROVAL_SHA256": hashlib.sha256(approval.read_bytes()).hexdigest(),
        "GOOGLE_OAUTH_ENABLED": True,
        "GOOGLE_OAUTH_CLIENT_ID": "synthetic-client",
        "GOOGLE_OAUTH_CLIENT_SECRET": "synthetic-secret",
        "GOOGLE_OAUTH_REDIRECT_URI": "https://enter.careers/api/v1/auth/google/callback/",
    }


def test_december_17_v16_approval_cannot_authorize_v17_policy():
    with override_settings(**_old_approval_settings()):
        with pytest.raises(google_signup.SignupUnavailable):
            google_signup.release()
        assert not google_signup_ready()


def test_unapproved_v18_draft_cannot_become_active(tmp_path):
    root = settings.BASE_DIR.parent
    (tmp_path / "TERMS_PUBLICATION.txt").write_bytes(
        (root / "deploy/TERMS_PUBLICATION.txt").read_bytes()
    )
    (tmp_path / "PRIVACY_POLICY_PUBLICATION.txt").write_bytes(
        (root / "deploy/PRIVACY_POLICY_V1_8_CONTACT_DRAFT.txt").read_bytes()
    )
    values = _old_approval_settings() | {
        "LEGAL_DOCUMENT_ROOT": str(tmp_path),
        "LEGAL_PRIVACY_VERSION": "enter-candidate-privacy-v1.8-contact",
    }
    with override_settings(**values):
        with pytest.raises(google_signup.SignupUnavailable):
            google_signup.release()
        assert not google_signup_ready()


def test_proposed_v19_and_terms_cannot_reuse_v16_google_approval(tmp_path):
    root = settings.BASE_DIR.parent
    drafts = {
        "TERMS_PUBLICATION.txt": "TERMS_V1_7_REGISTRATION_ACCURACY_DRAFT.txt",
        "PRIVACY_POLICY_PUBLICATION.txt": "PRIVACY_POLICY_V1_9_CONSOLIDATED_DRAFT.txt",
    }
    for destination, name in drafts.items():
        source = (root / "deploy" / name).read_text()
        (tmp_path / destination).write_text(source.replace(
            "PUBLICATION STATUS: DRAFT — NOT APPROVED",
            "PUBLICATION STATUS: APPROVED",
            1,
        ))
    values = _old_approval_settings() | {
        "LEGAL_DOCUMENT_ROOT": str(tmp_path),
        "LEGAL_PRIVACY_VERSION": "enter-candidate-privacy-v1.9-consolidated",
        "LEGAL_PRIVACY_SHA256": "62ff0d420cf62efc65281cacf416cae0799828c00ff1a9e37071683316f6e7ac",
        "LEGAL_TERMS_VERSION": "enter-candidate-terms-v1.7-registration-accuracy",
        "LEGAL_TERMS_SHA256": "520556574ebf915fe4ee6e9040505a03c6d01e914ea478fc138300cd79448f2f",
    }
    with override_settings(**values):
        with pytest.raises(google_signup.SignupUnavailable):
            google_signup.release()
        assert not google_signup_ready()


def test_amended_v19_approval_authorizes_exact_existing_journey():
    root = settings.BASE_DIR.parent
    approval = root / "review/google-signup-v1.9-consolidated/PRODUCTION_APPROVAL.json"
    record = json.loads(approval.read_text())
    values = _old_approval_settings() | {
        "LEGAL_PRIVACY_VERSION": record["documents"]["privacy"]["version"],
        "LEGAL_PRIVACY_SHA256": record["documents"]["privacy"]["sha256"],
        "LEGAL_TERMS_VERSION": record["documents"]["terms"]["version"],
        "LEGAL_TERMS_SHA256": record["documents"]["terms"]["sha256"],
        "LEGAL_RESUME_SERVICE_APPROVED": True,
        "LEGAL_RESUME_SERVICE_VERSION": "enter-resume-processing-service-v1.0",
        "LEGAL_RESUME_SERVICE_SHA256": (
            "0fc1268b040d98b079e58ad92a05a3725f7f45999e3283352697588d5b32a59b"
        ),
        "GOOGLE_SIGNUP_APPROVAL_FILE": str(approval),
        "GOOGLE_SIGNUP_APPROVAL_SHA256": hashlib.sha256(approval.read_bytes()).hexdigest(),
    }
    with override_settings(**values):
        release = google_signup.release()
        assert release["notice_sha256"] == google_signup.sha("")
        assert release["documents"]["privacy"]["version"] == (
            "enter-candidate-privacy-v1.9-consolidated"
        )
        assert google_signup_ready()


def test_synthetic_v19_package_requires_exact_text_and_no_notice(tmp_path):
    root = settings.BASE_DIR.parent
    request = json.loads((root.parent / "google-signup-v1.9-consolidated"
                          / "APPROVAL_REQUEST.json").read_text())
    manifest = root / request["review_manifest_path"]
    for destination, name in {
        "TERMS_PUBLICATION.txt": "TERMS_V1_7_REGISTRATION_ACCURACY_DRAFT.txt",
        "PRIVACY_POLICY_PUBLICATION.txt": "PRIVACY_POLICY_V1_9_CONSOLIDATED_DRAFT.txt",
        "RESUME_PROCESSING_PUBLICATION.txt": "RESUME_PROCESSING_PUBLICATION.txt",
    }.items():
        source = (root / "deploy" / name).read_text()
        (tmp_path / destination).write_text(source.replace(
            "PUBLICATION STATUS: DRAFT — NOT APPROVED",
            "PUBLICATION STATUS: APPROVED",
            1,
        ))
    approval = {
        "decision": "approved", "reviewer_name": "SYNTHETIC TEST ONLY",
        "reviewer_role": "TEST FIXTURE", "decision_reference": "NOT A REAL APPROVAL",
        "approved_at": timezone.now().isoformat(), "conditions": "none",
        "mechanism_id": request["mechanism_id"],
        "notice_sha256": request["notice_sha256"],
        "review_package_path": request["review_manifest_path"],
        "review_package_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
        "documents": request["documents"],
    }
    approval_file = tmp_path / "SYNTHETIC_TEST_APPROVAL.json"
    approval_file.write_text(json.dumps(approval))
    values = _old_approval_settings() | {
        "APP_ENV": "test", "LEGAL_DOCUMENT_ROOT": str(tmp_path),
        "LEGAL_PRIVACY_VERSION": request["documents"]["privacy"]["version"],
        "LEGAL_PRIVACY_SHA256": request["documents"]["privacy"]["sha256"],
        "LEGAL_TERMS_VERSION": request["documents"]["terms"]["version"],
        "LEGAL_TERMS_SHA256": request["documents"]["terms"]["sha256"],
        "LEGAL_RESUME_SERVICE_APPROVED": True,
        "LEGAL_RESUME_SERVICE_VERSION": request["documents"]["resume_processing"]["version"],
        "LEGAL_RESUME_SERVICE_SHA256": request["documents"]["resume_processing"]["sha256"],
        "GOOGLE_SIGNUP_APPROVAL_FILE": str(approval_file),
        "GOOGLE_SIGNUP_APPROVAL_SHA256": hashlib.sha256(approval_file.read_bytes()).hexdigest(),
    }
    with override_settings(**values):
        release = google_signup.release()
        assert release["notice_sha256"] == google_signup.sha("")
        assert (release["documents"]["privacy"]["sha256"]
                == request["documents"]["privacy"]["sha256"])
        assert google_signup_ready()
        terms = tmp_path / "TERMS_PUBLICATION.txt"
        terms.write_text(terms.read_text().replace("The candidate service is intended",
                                                  "A changed candidate service is intended"))
        with pytest.raises(google_signup.SignupUnavailable):
            google_signup.release()
