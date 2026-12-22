"""Pre-traffic signup gate tests, independent of production services."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import auth_signup_gate as gate  # noqa: E402
from warm_api_handover import GatewayFile  # noqa: E402


def approved_evidence():
    return {
        "google_signup_ready": True, "read_only": True,
        "mechanism_id": "enter-google-signup-no-notice-production-v1",
        "notice_version": "enter-google-signup-no-notice-production-v1",
        "notice_sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        "approval_sha256": "a" * 64,
        "privacy_version": "enter-candidate-privacy-v1.9-consolidated",
        "privacy_sha256": "b" * 64,
        "terms_version": "enter-candidate-terms-v1.7-registration-accuracy",
        "terms_sha256": "c" * 64,
    }


def test_staged_release_requires_approved_readiness_and_exact_no_notice_config(monkeypatch):
    seen = []

    def result(args):
        seen.append(args)
        if "check_signup_readiness" in args:
            return json.dumps(approved_evidence())
        return json.dumps({"status": 200, "enabled": True, "challenge": True,
                           "notice_version": approved_evidence()["notice_version"],
                           "notice_sha256": approved_evidence()["notice_sha256"]})

    monkeypatch.setattr(gate, "_run", result)
    assert gate.require_container("enter-staged-backend")
    assert len(seen) == 2
    assert "os.environ['ALLOWED_HOSTS'].split(',')[0]" in seen[1][-1]
    assert "'X-Forwarded-Proto':'https'" in seen[1][-1]


def test_staged_notice_change_blocks_traffic_switch(monkeypatch):
    calls = iter([approved_evidence(), {
        "status": 200, "enabled": True, "challenge": True,
        "notice_version": approved_evidence()["notice_version"],
        "notice_sha256": "f" * 64,
    }])
    monkeypatch.setattr(gate, "_run", lambda args: json.dumps(next(calls)))
    with pytest.raises(gate.SignupGateError, match="signup_public_configuration_unavailable"):
        gate.require_container("enter-staged-backend")


@pytest.mark.parametrize("result", [
    {"google_signup_ready": False, "read_only": True},
    {"google_signup_ready": True},
    {},
])
def test_december_17_style_unavailable_signup_blocks_activation(monkeypatch, result):
    monkeypatch.setattr(gate, "_run", lambda args: json.dumps(result))
    with pytest.raises(gate.SignupGateError, match="signup_readiness_not_approved"):
        gate.require_container("enter-staged-backend")


def test_admin_gateway_cannot_switch_without_gate(tmp_path):
    gateway = tmp_path / "Caddyfile"
    gateway.write_bytes(b"old upstream\n")
    transaction = GatewayFile(gateway, b"old upstream\n", b"new upstream\n",
                              tmp_path / "journal")
    with pytest.raises(RuntimeError, match="signup_gate_missing"):
        transaction.apply()
    assert gateway.read_bytes() == b"old upstream\n"


def test_unapproved_policy_keeps_original_gateway_and_unrelated_admin_change_can_pass(tmp_path):
    gateway = tmp_path / "Caddyfile"
    gateway.write_bytes(b"old upstream\n")
    state = {"ready": False}

    def check():
        if not state["ready"]:
            raise gate.SignupGateError("unapproved_privacy_policy")

    transaction = GatewayFile(gateway, b"old upstream\n", b"new upstream\n",
                              tmp_path / "journal", check)
    with pytest.raises(gate.SignupGateError):
        transaction.apply()
    assert gateway.read_bytes() == b"old upstream\n"
    state["ready"] = True  # Same policy and approval after an unrelated Admin code change.
    transaction.apply()
    assert gateway.read_bytes() == b"new upstream\n"
