import copy
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.contrib.auth.models import User
from django.db import connection, connections
from talent.candidate_discovery import source_catalog
from talent.job_duplicates import DuplicateJobWarning, job_key
from talent.job_publishing import JobForm, save_job
from talent.models import OpportunityPosting, OpportunityPublicationEvent

from tests.test_job_publishing import details, submit
from tests.test_staff_team import team as team

pytestmark = pytest.mark.django_db


def original_details():
    data = details()
    data["title"] = "  SENIOR Product Manager  "
    data["location"] = " Bangalore "
    return data


def confirmation(response):
    return response.context_data["duplicate_warning"].confirmation


def test_original_catalog_duplicate_warns_then_explicit_confirmation_publishes(team, mailoutbox):
    owner, *_ = team
    before = copy.deepcopy(source_catalog())
    data = original_details()
    response = submit(owner, "publish", data=data)
    assert response.status_code == 200
    assert b"A matching job already exists" in response.content
    assert b"Publish as a separate opening" in response.content
    assert b"/opportunities/senior-product-manager" in response.content
    assert (
        not OpportunityPosting.objects.exists() and not OpportunityPublicationEvent.objects.exists()
    )
    response = submit(
        owner, "publish", data={**data, "duplicate_confirmation": confirmation(response)}
    )
    assert response.status_code == 302
    row = OpportunityPosting.objects.get()
    assert row.state == "published"
    assert "_duplicate_review" not in row.published
    assert "duplicate_confirmation" not in row.published
    assert OpportunityPublicationEvent.objects.get().payload["_duplicate_review"][
        "matching_references"
    ] == ["senior-product-manager"]
    assert source_catalog() == before
    assert not mailoutbox


@pytest.mark.parametrize("state", ["draft", "published", "closed"])
def test_admin_jobs_are_checked_across_states(team, state):
    owner, *_ = team
    assert submit(owner, "publish" if state != "draft" else "save").status_code == 302
    existing = OpportunityPosting.objects.get()
    if state == "closed":
        assert submit(owner, "close", existing).status_code == 302
    before = list(OpportunityPosting.objects.values())
    warning = submit(owner, "publish")
    assert warning.status_code == 200 and b"A matching job already exists" in warning.content
    assert warning.context_data["duplicate_warning"].matches[0]["reference"] == existing.reference
    assert list(OpportunityPosting.objects.values()) == before


def test_pending_draft_does_not_hide_matching_live_snapshot_and_self_is_excluded(team):
    owner, *_ = team
    submit(owner, "publish")
    existing = OpportunityPosting.objects.get()
    assert submit(owner, "publish", existing).status_code == 302
    existing.refresh_from_db()
    changed = details(existing.version)
    changed["title"] = "Different saved draft"
    submit(owner, "save", existing, changed)
    warning = submit(owner, "publish")
    assert warning.status_code == 200
    assert warning.context_data["duplicate_warning"].matches[0]["status"] == "Published"


@pytest.mark.parametrize("changed", ["content", "actor", "new_match", "invalid_token"])
def test_confirmation_is_bound_to_content_actor_and_fresh_match_set(team, changed):
    owner, manager, *_ = team
    data = original_details()
    first = submit(owner, "publish", data=data)
    token = confirmation(first)
    actor = owner
    if changed == "content":
        data["salary"] = "75 LPA"
    elif changed == "actor":
        actor = manager
    elif changed == "new_match":
        assert submit(owner, "save", data=data).status_code == 302
    else:
        token = "invalid-review"
    count = OpportunityPosting.objects.count()
    response = submit(actor, "publish", data={**data, "duplicate_confirmation": token})
    assert response.status_code == 200 and b"A matching job already exists" in response.content
    assert OpportunityPosting.objects.count() == count
    assert not OpportunityPosting.objects.filter(state="published").exists()


def test_drafts_and_previews_can_be_saved_without_override(team):
    owner, *_ = team
    data = original_details()
    assert submit(owner, "save", data=data).status_code == 302
    row = OpportunityPosting.objects.get()
    assert submit(owner, "preview", row, {**data, "version": row.version}).status_code == 302
    row.refresh_from_db()
    assert row.state == "draft" and row.published is None


@pytest.mark.parametrize(
    "field,value", [("title", "Different title"), ("location", "Mumbai"), ("mode", "Remote")]
)
def test_all_three_fields_must_match(team, field, value):
    owner, *_ = team
    data = original_details()
    data[field] = value
    assert submit(owner, "publish", data=data).status_code == 302


def test_normalization_preserves_distinct_titles_and_matches_location_sets():
    left = {
        "title": "Product Manager — AI",
        "location": "Bangalore / Gurugram",
        "mode": "Work from office",
    }
    right = {"title": " product manager-AI ", "location": "Gurgaon, Bengaluru", "mode": "WFO"}
    assert job_key(left) == job_key(right)
    assert job_key({**left, "title": "C++ Engineer"}) != job_key({**left, "title": "C Engineer"})
    assert job_key({**left, "location": "Delhi/NCR"}) == job_key({**left, "location": "Delhi NCR"})


@pytest.mark.django_db(transaction=True)
def test_concurrent_admins_cannot_both_publish_unreviewed_duplicates(team):
    if connection.vendor != "postgresql":
        pytest.skip("PostgreSQL advisory transaction lock acceptance")
    owner, manager, *_ = team
    barrier = Barrier(2)

    def publish(pk):
        try:
            user = User.objects.get(pk=pk)
            form = JobForm(details())
            assert form.is_valid()
            barrier.wait(timeout=15)
            try:
                save_job(user, form, "publish")
                return "published"
            except DuplicateJobWarning:
                return "warning"
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(publish, [owner.pk, manager.pk]))
    assert sorted(results) == ["published", "warning"]
    assert OpportunityPosting.objects.filter(state="published").count() == 1


def test_expired_review_warns_again_without_publishing(team):
    import time
    from unittest.mock import patch

    owner, *_ = team
    data = original_details()
    token = confirmation(submit(owner, "publish", data=data))
    with patch("django.core.signing.time.time", return_value=time.time() + 901):
        response = submit(owner, "publish", data={**data, "duplicate_confirmation": token})
    assert response.status_code == 200
    assert response.context_data["duplicate_warning"]
    assert not OpportunityPosting.objects.exists()
