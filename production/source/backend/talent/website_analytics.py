"""Aggregate-only reporting. Never return candidate records or Google credentials."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from django.contrib import admin
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache

from .models import (
    CandidateProfile,
    CareerApplication,
    HiringEnquiry,
    OpportunityApplication,
    Resume,
)

PROPERTY = "568567986"
TZ = ZoneInfo("Asia/Kolkata")


def dates(query):
    today = timezone.now().astimezone(TZ).date()
    period = query.get("period", "30")
    if period == "custom":
        start, end = (
            date.fromisoformat(query.get("start", "")),
            date.fromisoformat(query.get("end", "")),
        )
    elif period == "yesterday":
        start = end = today - timedelta(days=1)
    elif period in {"1", "7", "30", "90"}:
        end = today
        start = end - timedelta(days=int(period) - 1)
    else:
        raise ValueError("Choose a valid date filter.")
    if start > end or end > today or (end - start).days > 365:
        raise ValueError("Choose a past date range of at most 366 days.")
    return start, end


def business_counts(start, end):
    lower = datetime.combine(start, time.min, TZ)
    upper = datetime.combine(end + timedelta(days=1), time.min, TZ)

    def count(model, field, **filters):
        return model.objects.filter(
            **{field + "__gte": lower, field + "__lt": upper}, **filters
        ).count()

    return {
        "Candidate registrations": count(CandidateProfile, "user__date_joined"),
        "Resume uploads": count(Resume, "uploaded_at"),
        "Job applications": count(OpportunityApplication, "created_at"),
        "Careers applications": count(CareerApplication, "created_at"),
        "Talent Network submissions": count(
            CandidateProfile, "submitted_at", talent_network_role__gt=""
        ),
        "Hiring enquiries": count(HiringEnquiry, "created_at"),
    }


def google_report(method, body):
    # ADC supports external-account AWS federation; no service-account key is required.
    import google.auth
    from google.auth.transport.requests import Request as AuthRequest

    credentials, _ = google.auth.default(
        scopes=["https://www.googleapis.com/auth/analytics.readonly"]
    )

    class BoundedAuthRequest(AuthRequest):
        def __call__(self, *args, **kwargs):
            kwargs["timeout"] = 10
            return super().__call__(*args, **kwargs)

    credentials.refresh(BoundedAuthRequest())
    request = Request(
        f"https://analyticsdata.googleapis.com/v1beta/properties/{PROPERTY}:{method}",
        data=json.dumps(body).encode(),
        headers={
            "Authorization": "Bearer " + credentials.token,
            "Content-Type": "application/json",
        },
    )
    with urlopen(request, timeout=10) as response:
        return json.load(response)


def traffic(start, end):
    key = f"enter-ga-v2:{start}:{end}"
    previous = cache.get(key)
    if previous and timezone.now().timestamp() - previous["timestamp"] < 300:
        return {**previous, "state": "cached"}
    if os.environ.get("ENTER_ANALYTICS_ENABLED") != "true":
        return {"state": "unavailable", "message": "Live Google Analytics is not configured."}
    try:
        reports = {}
        specs = {
            "summary": (
                [],
                [
                    "totalUsers",
                    "newUsers",
                    "sessions",
                    "screenPageViews",
                    "userEngagementDuration",
                    "activeUsers",
                ],
            ),
            "trend": (["date"], ["totalUsers", "newUsers", "sessions", "screenPageViews"]),
            "sources": (["sessionSource"], ["sessions"]),
            "pages": (["pagePath"], ["screenPageViews"]),
            "countries": (["country"], ["activeUsers"]),
            "devices": (["deviceCategory"], ["activeUsers"]),
        }
        specs["previous"] = specs["summary"]
        start_date, end_date = date.fromisoformat(str(start)), date.fromisoformat(str(end))
        previous_end = start_date - timedelta(days=1)
        previous_start = previous_end - (end_date - start_date)
        requests = []
        for name, (dimensions, metrics) in specs.items():
            body = {
                "dateRanges": [{"startDate": str(start), "endDate": str(end)}],
                "dimensions": [{"name": d} for d in dimensions],
                "metrics": [{"name": m} for m in metrics],
                "limit": 366 if name == "trend" else 20,
            }
            if name == "previous":
                body["dateRanges"] = [
                    {"startDate": str(previous_start), "endDate": str(previous_end)}
                ]
            if name == "trend":
                body["orderBys"] = [{"dimension": {"dimensionName": "date"}}]
            elif dimensions:
                body["orderBys"] = [{"metric": {"metricName": metrics[0]}, "desc": True}]
            requests.append(body)
        results = []
        batches = [requests[offset : offset + 5] for offset in range(0, len(requests), 5)]
        # Independent Google batches can run together; map preserves report order.
        with ThreadPoolExecutor(max_workers=2) as executor:
            responses = executor.map(
                lambda batch: google_report("batchRunReports", {"requests": batch}), batches
            )
            for response in responses:
                results.extend(response["reports"])
        reports = dict(zip(specs, results, strict=True))
        value = {"reports": reports, "timestamp": timezone.now().timestamp(), "state": "live"}
        cache.set(key, value, 86400)
        return value
    except Exception:
        # Do not expose provider errors, tokens or credential paths to the browser.
        if previous:
            return {
                **previous,
                "state": "stale",
                "message": "Google Analytics could not refresh. Showing saved data.",
            }
        return {
            "state": "error",
            "message": "Google Analytics is unavailable. Check backend access and credentials.",
        }


def allowed(user):
    return user.is_active and user.is_staff and user.is_superuser


@never_cache
def dashboard(request):
    if not allowed(request.user):
        raise PermissionDenied
    return render(
        request,
        "admin/website_analytics.html",
        {**admin.site.each_context(request), "title": "Website Analytics"},
    )


@never_cache
def data(request):
    if not allowed(request.user):
        raise PermissionDenied
    try:
        start, end = dates(request.GET)
    except ValueError:
        return JsonResponse(
            {"error": "Choose valid dates, up to 366 days, ending today or earlier."}, status=400
        )
    # Only network reporting runs in threads; database counts stay on this request.
    with ThreadPoolExecutor(max_workers=2) as executor:
        traffic_future = executor.submit(traffic, start, end)
        realtime_future = executor.submit(realtime_report)
        business = business_counts(start, end)
        traffic_result = traffic_future.result()
        realtime_result = realtime_future.result()
    payload = {
        "start": str(start),
        "end": str(end),
        "timezone": str(TZ),
        "business": business,
    }
    payload["traffic"] = traffic_result
    payload["realtime"] = realtime_result
    return JsonResponse(payload)


def realtime_report():
    # Realtime is cached independently from historical date ranges.
    realtime = cache.get("enter-ga-realtime")
    if realtime is None and os.environ.get("ENTER_ANALYTICS_ENABLED") == "true":
        try:
            realtime = google_report("runRealtimeReport", {"metrics": [{"name": "activeUsers"}]})
            cache.set("enter-ga-realtime", realtime, 60)
        except Exception:
            realtime = None
    return realtime
