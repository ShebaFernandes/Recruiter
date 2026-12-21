"""Separate staff-facing workspace URLs from the Superadmin entrance.

The same registered views and permission checks handle both entrances. Only the
request path and generated navigation URLs are adapted; no data checks are bypassed.
"""

import json
import re
from html import escape, unescape
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from django.http import HttpResponseForbidden, HttpResponseNotFound, HttpResponseRedirect

ROUTES = (
    ("/workspace/candidate-import/", "/admin/candidate-import/"),
    ("/workspace/jobs/", "/admin/jobs/"),
    ("/workspace/candidates/", "/admin/talent/candidateprofile/"),
    ("/workspace/career-applications/", "/admin/talent/careerapplication/"),
    ("/workspace/company-enquiries/", "/admin/talent/hiringenquiry/"),
    ("/workspace/layoff-enquiries/", "/admin/talent/employeetransitionenquiry/"),
    ("/workspace/resumes/", "/admin/talent/resume/"),
    ("/workspace/experience/", "/admin/talent/workexperience/"),
    ("/workspace/job-applications/", "/admin/talent/opportunityapplication/"),
    ("/workspace/opportunities/", "/admin/opportunities/"),
    ("/workspace/team/", "/admin/team/"),
    ("/workspace/account/", "/admin/account/"),
    ("/workspace/password-change/", "/admin/password_change/"),
    ("/workspace/login/", "/admin/login/"),
    ("/workspace/logout/", "/admin/logout/"),
    ("/workspace/talent/", "/admin/talent/"),
    ("/workspace/", "/admin/"),
)
ATTRIBUTE_URL = re.compile(r"""(\b(?:href|action)=["'])(/admin/[^"']*)(["'])""")


def admin_path(path):
    for workspace, admin in ROUTES:
        if workspace == "/workspace/":
            return admin if path == workspace else None
        if path.startswith(workspace):
            return admin + path[len(workspace) :]
    return None


def workspace_url(url):
    parts = urlsplit(url)
    if parts.scheme or parts.netloc:
        return None
    path = parts.path
    target = None
    for workspace, admin in ROUTES:
        if admin == "/admin/":
            if path == admin:
                target = workspace
            break
        if path.startswith(admin):
            target = workspace + path[len(admin) :]
            break
    if target is None:
        return None
    query = [
        (key, workspace_url(value) or value) if key == "next" else (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
    ]
    return urlunsplit(("", "", target, urlencode(query), parts.fragment))


def workspace_markup(html):
    def replace(match):
        url = unescape(match[2])
        return match[1] + escape(workspace_url(url) or url, quote=True) + match[3]

    return ATTRIBUTE_URL.sub(replace, html)


class StaffWorkspaceMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        original_path, original_info = request.path, request.path_info
        is_workspace = original_info.startswith("/workspace/")
        if original_info == "/workspace":
            return HttpResponseRedirect("/workspace/")
        if original_info.startswith("/admin/") and request.user.is_authenticated:
            if not request.user.is_superuser:
                target = workspace_url(request.get_full_path())
                if target is None:
                    return HttpResponseForbidden("This page is available only to Superadmins.")
                if request.method in {"GET", "HEAD"}:
                    return HttpResponseRedirect(target)
                # Never replay a modifying request across entrances.
                return HttpResponseForbidden("Use the workspace URL for this action.")
        if not is_workspace:
            return self.get_response(request)
        canonical = admin_path(original_info)
        if canonical is None:
            if request.method in {"GET", "HEAD"} and admin_path(original_info + "/"):
                suffix = (
                    "?" + request.META["QUERY_STRING"] if request.META.get("QUERY_STRING") else ""
                )
                return HttpResponseRedirect(original_info + "/" + suffix)
            return HttpResponseNotFound()
        if request.user.is_authenticated and request.user.is_superuser:
            query = "?" + request.META["QUERY_STRING"] if request.META.get("QUERY_STRING") else ""
            if request.method in {"GET", "HEAD"}:
                return HttpResponseRedirect(canonical + query)
            return HttpResponseForbidden("Use the Superadmin URL for this action.")
        request.is_workspace = True
        request.workspace_path = original_info
        request.path = request.path_info = canonical
        try:
            response = self.get_response(request)
            location = response.get("Location")
            if location:
                response["Location"] = workspace_url(location) or location
            if not response.streaming and response.get("Content-Type", "").startswith("text/html"):
                html = response.content.decode(response.charset)
                html = workspace_markup(html)
                response.content = html.encode(response.charset)
                if response.has_header("Content-Length"):
                    response["Content-Length"] = str(len(response.content))
            elif (
                not response.streaming
                and canonical.endswith("/sheet-cell/")
                and response.get("Content-Type", "").startswith("application/json")
            ):
                payload = json.loads(response.content)
                if isinstance(payload, dict) and isinstance(payload.get("html"), str):
                    payload["html"] = workspace_markup(payload["html"])
                    response.content = json.dumps(payload).encode(response.charset)
                    if response.has_header("Content-Length"):
                        response["Content-Length"] = str(len(response.content))
            return response
        finally:
            request.path, request.path_info = original_path, original_info
