"""Review matching listings before publishing; never merge or rewrite existing jobs."""

import hashlib
import json
import re
import unicodedata

from django.conf import settings
from django.core import signing
from django.db import connection
from django.urls import reverse

from .models import OpportunityPosting

SALT = "enter-job-duplicate-review-v1"
REVIEW_TTL = 15 * 60
# Serializes publisher writes across administrators, including concurrent first publications.
PUBLISH_LOCK = 0x454E544A4F42


class DuplicateJobWarning(Exception):
    def __init__(self, matches, confirmation):
        self.matches = matches
        self.confirmation = confirmation
        super().__init__("Review matching jobs before publishing.")


def lock_job_writes():
    if connection.vendor == "postgresql":
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(%s)", [PUBLISH_LOCK])


def normalize(value):
    value = unicodedata.normalize("NFKC", str(value)).casefold()
    value = re.sub(r"[–—−]", "-", value)
    return " ".join(value.split())


def job_key(payload):
    title = re.sub(r"\s*-\s*", "-", normalize(payload.get("title", "")))
    location = re.sub(
        r"\bdelhi\s*[/ -]*\s*ncr\b", "delhi ncr", normalize(payload.get("location", ""))
    )
    aliases = {"bangalore": "bengaluru", "gurugram": "gurgaon"}
    places = sorted(
        {
            aliases.get(part.strip(), part.strip())
            for part in re.split(r"[/,;|]", location)
            if part.strip()
        }
    )
    mode_aliases = {
        "on-site": "wfo",
        "onsite": "wfo",
        "on site": "wfo",
        "work from office": "wfo",
        "work-from-office": "wfo",
    }
    modes = sorted(
        {
            mode_aliases.get(part.strip(), part.strip())
            for part in normalize(payload.get("mode", "")).split("/")
            if part.strip()
        }
    )
    return title, tuple(places), tuple(modes)


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def matching_jobs(payload, exclude_reference=None):
    from .candidate_discovery import source_catalog

    target = job_key(payload)
    if not all(target):
        return []
    matches = []
    for job in source_catalog():
        if job_key(job) == target:
            matches.append(
                {
                    "reference": job["id"],
                    "title": job["title"],
                    "location": job["location"],
                    "mode": job["mode"],
                    "status": "Published",
                    "url": settings.FRONTEND_URL.rstrip("/") + "/opportunities/" + job["id"],
                    "revision": digest(job),
                }
            )
    for row in OpportunityPosting.objects.exclude(reference=exclude_reference).order_by("pk"):
        snapshots = []
        if row.published:
            snapshots.append((row.published, "Published" if row.state == "published" else "Closed"))
        snapshots.append((row.draft, "Draft" if row.state != "closed" else "Closed"))
        matched = next(((job, status) for job, status in snapshots if job_key(job) == target), None)
        if matched:
            job, status = matched
            matches.append(
                {
                    "reference": row.reference,
                    "title": job["title"],
                    "location": job.get("location", ""),
                    "mode": job.get("mode", ""),
                    "status": status,
                    "url": reverse("admin:enter_job_edit", args=[row.reference]),
                    "revision": digest([row.version, row.state, row.draft, row.published]),
                }
            )
    return matches


def review_duplicates(actor, payload, reference, version, confirmation):
    matches = matching_jobs(payload, reference)
    if not matches:
        return []
    expected = {
        "actor": actor.pk,
        "reference": reference or "",
        "version": version,
        "content": digest(payload),
        "matches": digest(sorted(matches, key=lambda row: row["reference"])),
    }
    try:
        confirmed = signing.loads(confirmation, salt=SALT, max_age=REVIEW_TTL) == expected
    except (signing.BadSignature, TypeError, ValueError):
        confirmed = False
    if not confirmed:
        raise DuplicateJobWarning(matches, signing.dumps(expected, salt=SALT))
    return [row["reference"] for row in matches]
