"""Shared fail-closed signup gate for every production activation path.

The warm-container probe may create only an expiring OAuth challenge through
the existing public configuration endpoint. It never registers a candidate.
Routine monitoring uses the separate read-only readiness endpoint instead.
"""

import json
import re
import subprocess
import urllib.request


class SignupGateError(RuntimeError):
    pass


def _require(condition, code):
    if not condition:
        raise SignupGateError(code)


def _run(args):
    try:
        return subprocess.check_output(args, text=True, stderr=subprocess.DEVNULL, timeout=30)
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        raise SignupGateError("signup_readiness_command_failed") from error


def require_container(container, *, probe_public_configuration=True):
    """Check the candidate release before any gateway, frontend or worker switch."""
    _require(bool(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{1,127}", container)),
             "invalid_signup_container")
    result = json.loads(_run([
        "docker", "exec", "-w", "/app/backend", container,
        "python", "manage.py", "check_signup_readiness",
    ]))
    _require(result.get("google_signup_ready") is True and result.get("read_only") is True,
             "signup_readiness_not_approved")
    required = ("mechanism_id", "notice_version", "notice_sha256", "approval_sha256",
                "privacy_version", "privacy_sha256", "terms_version", "terms_sha256")
    _require(all(isinstance(result.get(key), str) and result[key] for key in required)
             and all(re.fullmatch(r"[a-f0-9]{64}", result[key]) for key in
                     ("notice_sha256", "approval_sha256", "privacy_sha256", "terms_sha256")),
             "signup_release_evidence_missing")
    if probe_public_configuration:
        code = (
            "import hashlib,json,os,urllib.request; "
            "u='http://127.0.0.1:8000/api/v1/auth/google/config/'; "
            "h={'Host':os.environ['ALLOWED_HOSTS'].split(',')[0],"
            "'X-Forwarded-Proto':'https'}; "
            "r=urllib.request.urlopen(urllib.request.Request(u,headers=h),timeout=15); "
            "d=json.load(r); n=d.get('signup_notice') or {}; "
            "print(json.dumps({'status':r.status,'enabled':d.get('enabled'),"
            "'challenge':bool(n.get('challenge')),'notice_version':n.get('version'),"
            "'notice_sha256':hashlib.sha256(n['text'].encode()).hexdigest() "
            "if isinstance(n.get('text'),str) else None}))"
        )
        config = json.loads(_run(["docker", "exec", container, "python", "-c", code]))
        _require(config == {"status": 200, "enabled": True, "challenge": True,
                            "notice_version": result["notice_version"],
                            "notice_sha256": result["notice_sha256"]},
                 "signup_public_configuration_unavailable")
    return True


def require_public(origin="https://enter.careers"):
    """Post-switch public readiness; no candidate account or legal record writes."""
    _require(origin == "https://enter.careers", "unreviewed_signup_origin")
    try:
        with urllib.request.urlopen(origin + "/api/v1/auth/google/readiness/", timeout=15) as r:
            result = json.load(r)
            _require(r.status == 200 and result == {"ready": True},
                     "public_signup_readiness_failed")
    except (OSError, ValueError) as error:
        raise SignupGateError("public_signup_readiness_failed") from error
    return True
