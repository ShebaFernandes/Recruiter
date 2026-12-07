"""Signed, account-free opt-out; GET confirms and POST disables email alerts."""

from django.core import signing
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import HttpResponse
from django.utils.html import escape
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny

from .discovery_models import CandidateRoleWatch
from .role_alert_delivery import UNSUBSCRIBE_SALT, cancel_watch


def response_page(text, status=200):
    result = HttpResponse(
        '<!doctype html><html lang="en"><meta name="viewport" '
        'content="width=device-width,initial-scale=1"><title>ENTER job alerts</title>'
        "<style>body{font:14px/1.6 system-ui;background:#faf7f0;color:#303840;"
        "margin:0;min-height:100vh;display:grid;place-items:center}main{max-width:360px;"
        "margin:24px;padding:24px;background:white;border:1px solid #e5e2db;"
        "border-radius:14px}h1{font-size:20px}button{background:#222;color:white;"
        "border:0;border-radius:20px;padding:10px 20px;cursor:pointer}</style>"
        f"<main>{text}</main></html>",
        status=status,
    )
    result["Cache-Control"] = "no-store"
    result["Referrer-Policy"] = "no-referrer"
    result["X-Frame-Options"] = "DENY"
    return result


@api_view(["GET", "POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def unsubscribe(request):
    token = request.query_params.get("token", "")
    try:
        data = signing.loads(token, salt=UNSUBSCRIBE_SALT)
        watch_id, key = data["watch"], data["key"]
        if not CandidateRoleWatch.objects.filter(pk=watch_id, unsubscribe_key=key).exists():
            raise ValueError("Invalid subscription")
    except (signing.BadSignature, KeyError, TypeError, ValueError, ValidationError):
        return response_page(
            "<h1>Link unavailable</h1><p>Sign in to ENTER and turn off "
            "job alerts on the Opportunities page.</p>",
            400,
        )
    if request.method == "GET":
        return response_page(
            "<h1>Stop matching-job emails?</h1><p>You can continue to "
            'browse and apply for jobs.</p><form method="post">'
            f'<input type="hidden" name="token" value="{escape(token)}">'
            '<button type="submit">Unsubscribe</button></form>'
        )
    with transaction.atomic():
        watch = CandidateRoleWatch.objects.select_for_update().get(pk=watch_id)
        cancel_watch(watch)
    return response_page(
        "<h1>You’re unsubscribed.</h1><p>Matching-job emails are off. "
        "You can turn them on again from Opportunities.</p>"
    )
