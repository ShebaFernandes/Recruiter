"""Use the actual pre-permission historical ORM to exercise retained-API deletion."""

import pytest
from django.contrib.auth.models import User
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from talent.models import (
    CandidateProfile,
    CareerApplication,
    Resume,
    ResumeAIRestriction,
    ResumeServiceRequest,
)

pytestmark = pytest.mark.django_db


def old_apps():
    return (
        MigrationExecutor(connection)
        .loader.project_state([("talent", "0078_resume_field_result_idempotency")])
        .apps
    )


def event(resume, actor):
    return ResumeServiceRequest.objects.create(
        resume=resume,
        actor=actor,
        flow="candidate" if resume.candidate_id else "career_application",
        action="profile_submit" if resume.candidate_id else "career_submit",
        resume_version=1,
        file_sha256="a" * 64,
        notice_version="fictional",
        notice_sha256="b" * 64,
        notice_text="Fictional only",
        decision_reference="fictional",
        privacy_version="fictional",
        privacy_sha256="c" * 64,
    )


@pytest.mark.parametrize("kind", ["candidate", "career"])
def test_retained_0078_api_can_delete_owner_with_new_permission_rows(kind):
    user = User.objects.create_user("fictional-rollback-owner")
    if kind == "candidate":
        owner = CandidateProfile.objects.create(user=user)
        resume = Resume.objects.create(candidate=owner)
        restriction = ResumeAIRestriction.objects.create(
            candidate=owner, kind="refused", reference_sha256="d" * 64
        )
        old_model = old_apps().get_model("talent", "CandidateProfile")
    else:
        owner = CareerApplication.objects.create(name="Fictional only")
        resume = Resume.objects.create(career_application=owner)
        restriction = ResumeAIRestriction.objects.create(
            career_application=owner, kind="refused", reference_sha256="d" * 64
        )
        old_model = old_apps().get_model("talent", "CareerApplication")
    request = event(resume, user)
    old_model.objects.get(pk=owner.pk).delete()
    with connection.cursor() as cursor:
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    assert not Resume.objects.filter(pk=resume.pk).exists()
    assert not ResumeServiceRequest.objects.filter(pk=request.pk).exists()
    assert not ResumeAIRestriction.objects.filter(pk=restriction.pk).exists()


def test_retained_api_can_delete_a_support_actor_without_deleting_owner_evidence():
    actor = User.objects.create_user("fictional-rollback-actor")
    owner = CandidateProfile.objects.create(
        user=User.objects.create_user("fictional-separate-owner")
    )
    resume = Resume.objects.create(candidate=owner)
    request = event(resume, actor)
    restriction = ResumeAIRestriction.objects.create(
        candidate=owner, kind="withdrawn", reference_sha256="d" * 64, recorded_by=actor
    )
    old_apps().get_model("auth", "User").objects.get(pk=actor.pk).delete()
    with connection.cursor() as cursor:
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    request.refresh_from_db()
    restriction.refresh_from_db()
    assert request.actor_id is None and restriction.recorded_by_id is None
    assert CandidateProfile.objects.filter(pk=owner.pk).exists()
