import smtplib
from datetime import timedelta
from urllib.parse import urlsplit

import pytest
from django.core import mail, signing
from django.utils import timezone
from talent import candidate_discovery as discovery
from talent.discovery_models import CandidateJobEmail, CandidateRoleAlert, CandidateRoleWatch
from talent.models import Resume
from talent.role_alert_delivery import (
    UNSUBSCRIBE_SALT,
    deliver_digest,
    process_alerts,
    unsubscribe_url,
)

from .test_candidate_discovery import account

pytestmark = pytest.mark.django_db
URL = "/api/v1/candidate/role-watch/"


def setup_watch(client, monkeypatch, roles=None):
    profile = account(client)
    profile.user.email = "synthetic@example.com"
    profile.user.save()
    Resume.objects.create(
        candidate=profile,
        file="synthetic.docx",
        original_name="test.docx",
        processing_status="completed",
        scan_status="clean",
    )
    jobs = roles if roles is not None else [job()]
    monkeypatch.setattr(discovery, "catalog", lambda: jobs)
    return profile, jobs


def job(key="synthetic-go-job", **overrides):
    return {
        "id": key,
        "title": "Synthetic Go Engineer",
        "skills": ["Golang"],
        "experience": "4–6 years",
        "location": "Remote",
        "mode": "Remote",
        **overrides,
    }


def enable(client):
    result = client.put(URL, {"enabled": True}, format="json")
    assert result.status_code == 200
    return result


def test_initial_digest_has_all_current_matches_and_apply_links(client, monkeypatch):
    setup_watch(client, monkeypatch, [job("one"), job("two")])
    assert enable(client).data["initial_matches"] == 2
    process_alerts()
    assert len(mail.outbox) == 1
    email = mail.outbox[0]
    assert email.to == ["synthetic@example.com"]
    for key in ["one", "two"]:
        assert f"/opportunities/{key}?apply=1" in email.body
    assert email.body.count("View job & apply:") == 2
    assert "View job &amp; apply" in email.alternatives[0].content
    assert "List-Unsubscribe" in email.extra_headers
    assert CandidateJobEmail.objects.get().state == "sent"
    assert CandidateRoleAlert.objects.filter(email_state="sent").count() == 2


def test_new_job_matches_delivers_without_candidate_page_visit(client, monkeypatch):
    _, jobs = setup_watch(client, monkeypatch)
    enable(client)
    process_alerts()
    jobs.append(job("new-job"))
    process_alerts()
    process_alerts()
    assert len(mail.outbox) == 2
    assert "/opportunities/new-job?apply=1" in mail.outbox[-1].body
    assert "/opportunities/synthetic-go-job?" not in mail.outbox[-1].body


def test_repeated_enabling_and_reenable_do_not_duplicate_sent_jobs(client, monkeypatch):
    setup_watch(client, monkeypatch)
    enable(client)
    enable(client)
    process_alerts()
    assert client.put(URL, {"enabled": False}, format="json").status_code == 200
    enable(client)
    process_alerts()
    assert len(mail.outbox) == 1
    assert CandidateJobEmail.objects.count() == 1


def test_initial_empty_or_non_matching_jobs_send_nothing(client, monkeypatch):
    setup_watch(client, monkeypatch, [job(skills=["React"])])
    assert enable(client).data["initial_matches"] == 0
    process_alerts()
    assert not mail.outbox
    assert not CandidateJobEmail.objects.exists()


@pytest.mark.parametrize("experience", ["7–10 years", "6 years", "Unknown"])
def test_experience_must_match_for_email(client, monkeypatch, experience):
    setup_watch(client, monkeypatch, [job(experience=experience)])
    enable(client)
    process_alerts()
    assert not mail.outbox


def test_missing_experience_does_not_generate_an_email(client, monkeypatch):
    profile, _ = setup_watch(client, monkeypatch)
    profile.total_experience = 0
    profile.save()
    enable(client)
    process_alerts()
    assert not mail.outbox


def test_opt_out_cancels_queued_initial_and_new_jobs(client, monkeypatch):
    _, jobs = setup_watch(client, monkeypatch)
    enable(client)
    client.put(URL, {"enabled": False}, format="json")
    jobs.append(job("new"))
    process_alerts()
    assert not mail.outbox
    assert CandidateJobEmail.objects.get().state == "cancelled"
    assert CandidateRoleAlert.objects.get().email_state == "cancelled"


def test_reenable_can_send_previously_cancelled_but_never_sent_jobs(client, monkeypatch):
    setup_watch(client, monkeypatch)
    enable(client)
    client.put(URL, {"enabled": False}, format="json")
    enable(client)
    process_alerts()
    process_alerts()
    assert len(mail.outbox) == 1


def test_unsubscribe_get_is_safe_post_disables_without_login(client, monkeypatch):
    profile, _ = setup_watch(client, monkeypatch)
    enable(client)
    watch = CandidateRoleWatch.objects.get(candidate=profile)
    link = urlsplit(unsubscribe_url(watch))
    path = link.path + "?" + link.query
    client.force_authenticate(None)
    assert client.get(path).status_code == 200
    watch.refresh_from_db()
    assert watch.enabled  # Email link scanners cannot unsubscribe with a GET.
    assert client.post(path, {"List-Unsubscribe": "One-Click"}).status_code == 200
    watch.refresh_from_db()
    assert not watch.enabled
    assert client.post(path, {}).status_code == 200
    process_alerts()
    assert not mail.outbox


def test_tampered_and_other_account_tokens_do_not_disable_subscription(client, monkeypatch):
    profile, _ = setup_watch(client, monkeypatch)
    enable(client)
    watch = CandidateRoleWatch.objects.get(candidate=profile)
    client.force_authenticate(None)
    url = "/api/v1/candidate/job-alerts/unsubscribe/?token="
    assert client.post(url + "tampered", {}).status_code == 400
    wrong = signing.dumps({"watch": watch.pk, "key": "bad"}, salt=UNSUBSCRIBE_SALT)
    assert client.post(url + wrong, {}).status_code == 400
    watch.refresh_from_db()
    assert watch.enabled


@pytest.mark.parametrize(
    "changes",
    [
        {"active": False},
        {"published": False},
        {"expires_at": "2000-01-01T00:00:00Z"},
        {"expires_at": "2026-99-99T00:00:00Z"},
    ],
)
def test_closed_expired_invalid_jobs_not_in_initial_digest(client, monkeypatch, changes):
    setup_watch(client, monkeypatch, [job(**changes)])
    enable(client)
    process_alerts()
    assert not mail.outbox


def test_job_expiring_or_becoming_nonmatching_before_delivery_is_removed(client, monkeypatch):
    profile, jobs = setup_watch(client, monkeypatch, [job("one"), job("two")])
    enable(client)
    jobs[0]["active"] = False
    profile.skills = ["React"]
    profile.save()
    process_alerts()
    assert not mail.outbox
    assert CandidateJobEmail.objects.get().state == "cancelled"


def test_retry_of_safe_connection_failure_sends_once(client, monkeypatch):
    setup_watch(client, monkeypatch)
    enable(client)
    from django.core.mail import get_connection

    connection = get_connection()
    original = connection.open
    monkeypatch.setattr(connection, "open", lambda: (_ for _ in ()).throw(ConnectionError()))
    process_alerts(connection)
    batch = CandidateJobEmail.objects.get()
    assert batch.state == "retry"
    assert not mail.outbox
    monkeypatch.setattr(connection, "open", original)
    batch.available_at = timezone.now() - timedelta(seconds=1)
    batch.save()
    process_alerts(connection)
    process_alerts(connection)
    assert len(mail.outbox) == 1
    batch.refresh_from_db()
    assert batch.state == "sent"
    assert batch.attempts == 2


def test_ambiguous_send_is_held_and_never_replayed(client, monkeypatch):
    setup_watch(client, monkeypatch)
    enable(client)

    def fail(*args, **kwargs):
        raise TimeoutError("synthetic acceptance unknown")

    monkeypatch.setattr("talent.role_alert_delivery.EmailMultiAlternatives.send", fail)
    process_alerts()
    batch = CandidateJobEmail.objects.get()
    assert batch.state == "held"
    process_alerts()
    client.put(URL, {"enabled": False}, format="json")
    enable(client)
    process_alerts()
    assert not mail.outbox
    assert CandidateJobEmail.objects.count() == 1
    assert CandidateJobEmail.objects.get().attempts == 1


def test_crashed_sending_claim_is_not_automatically_retried(client, monkeypatch):
    setup_watch(client, monkeypatch)
    enable(client)
    batch = CandidateJobEmail.objects.get()
    batch.state = "sending"
    batch.save()
    deliver_digest(batch.pk)
    assert not mail.outbox


def test_explicit_smtp_rejection_is_safely_retried(client, monkeypatch):
    setup_watch(client, monkeypatch)
    enable(client)

    def reject(*args, **kwargs):
        raise smtplib.SMTPDataError(451, b"synthetic temporary rejection")

    monkeypatch.setattr("talent.role_alert_delivery.EmailMultiAlternatives.send", reject)
    process_alerts()
    batch = CandidateJobEmail.objects.get()
    assert batch.state == "retry"
    assert batch.attempts == 1
    assert not mail.outbox


def test_legacy_in_account_rows_only_email_on_explicit_initial_opt_in(client, monkeypatch):
    profile, _ = setup_watch(client, monkeypatch)
    CandidateRoleAlert.objects.create(candidate=profile, opportunity_id=job()["id"])
    enable(client)
    process_alerts()
    assert len(mail.outbox) == 1
    process_alerts()
    assert len(mail.outbox) == 1


def test_unverified_or_unsafe_cv_blocks_delivery(client, monkeypatch):
    profile, _ = setup_watch(client, monkeypatch)
    enable(client)
    profile.resumes.update(scan_status="infected")
    process_alerts()
    assert not mail.outbox


def test_account_ownership_and_sender_names(client, monkeypatch):
    profile, _ = setup_watch(client, monkeypatch)
    profile.full_name = "Synthetic Candidate"
    profile.save()
    enable(client)
    process_alerts()
    assert mail.outbox[0].body.startswith("Dear Synthetic,")
    assert "synthetic@example.com" in mail.outbox[0].to


def test_retries_are_bounded(client, monkeypatch):
    setup_watch(client, monkeypatch)
    enable(client)
    from django.core.mail import get_connection

    connection = get_connection()
    monkeypatch.setattr(connection, "open", lambda: (_ for _ in ()).throw(ConnectionError()))
    for _ in range(5):
        CandidateJobEmail.objects.update(available_at=timezone.now() - timedelta(seconds=1))
        process_alerts(connection)
    batch = CandidateJobEmail.objects.get()
    assert batch.state == "failed"
    assert batch.attempts == 3
    assert not mail.outbox


def test_repeat_claim_and_republish_cannot_send_duplicate(client, monkeypatch):
    _, jobs = setup_watch(client, monkeypatch)
    enable(client)
    batch = CandidateJobEmail.objects.get()
    deliver_digest(batch.pk)
    deliver_digest(batch.pk)
    saved = jobs.pop()
    process_alerts()
    jobs.append(saved)
    process_alerts()
    assert len(mail.outbox) == 1


def test_partial_expiry_omits_only_closed_job_from_digest(client, monkeypatch):
    _, jobs = setup_watch(client, monkeypatch, [job("one"), job("two")])
    enable(client)
    jobs[0]["active"] = False
    process_alerts()
    assert len(mail.outbox) == 1
    assert "/opportunities/two?apply=1" in mail.outbox[0].body
    assert "/opportunities/one?" not in mail.outbox[0].body
    assert CandidateRoleAlert.objects.get(opportunity_id="one").email_state == "cancelled"


def test_worker_optout_race_rechecks_after_claim(client, monkeypatch):
    setup_watch(client, monkeypatch)
    enable(client)
    original = CandidateJobEmail.save
    triggered = False

    def save_then_opt_out(instance, *args, **kwargs):
        nonlocal triggered
        result = original(instance, *args, **kwargs)
        if instance.state == "sending" and not triggered:
            triggered = True
            CandidateRoleWatch.objects.filter(candidate=instance.candidate).update(enabled=False)
        return result

    monkeypatch.setattr(CandidateJobEmail, "save", save_then_opt_out)
    process_alerts()
    assert not mail.outbox
    assert CandidateJobEmail.objects.get().state == "cancelled"


@pytest.mark.django_db(transaction=True)
def test_concurrent_workers_only_send_one_digest(client, monkeypatch):
    import threading
    from concurrent.futures import ThreadPoolExecutor

    from django.db import close_old_connections, connections

    setup_watch(client, monkeypatch)
    enable(client)
    batch = CandidateJobEmail.objects.get()
    entered, release = threading.Event(), threading.Event()
    transferred = []

    class Connection:
        def open(self):
            return True

        def send_messages(self, messages):
            transferred.extend(messages)
            entered.set()
            assert release.wait(5)
            return 1

    def send():
        close_old_connections()
        try:
            deliver_digest(batch.pk, Connection())
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(send)
        try:
            assert entered.wait(5)
            second = pool.submit(send)
        finally:
            release.set()
        first.result(timeout=5)
        second.result(timeout=5)
    assert len(transferred) == 1
    assert CandidateJobEmail.objects.get().state == "sent"


def test_confirmed_zero_experience_can_match_entry_level_jobs(client, monkeypatch):
    profile, _ = setup_watch(client, monkeypatch, [job(experience="0–2 years")])
    profile.total_experience = 0
    profile.experience_provenance = "candidate"
    profile.save()
    enable(client)
    process_alerts()
    assert len(mail.outbox) == 1


def test_old_enabled_legacy_watch_does_not_replay_historical_in_account_rows(client, monkeypatch):
    profile, jobs = setup_watch(client, monkeypatch)
    CandidateRoleWatch.objects.create(
        candidate=profile, enabled=True, seen_ids=[role["id"] for role in jobs]
    )
    CandidateRoleAlert.objects.create(candidate=profile, opportunity_id=jobs[0]["id"])
    process_alerts()
    assert not mail.outbox


def test_new_publication_waits_for_cv_processing_before_marking_seen(client, monkeypatch):
    profile, jobs = setup_watch(client, monkeypatch)
    enable(client)
    process_alerts()
    jobs.append(job("published-during-processing"))
    profile.resumes.update(processing_status="processing")
    process_alerts()
    assert len(mail.outbox) == 1
    watch = CandidateRoleWatch.objects.get(candidate=profile)
    assert "published-during-processing" not in watch.seen_ids
    profile.resumes.update(processing_status="completed")
    process_alerts()
    assert len(mail.outbox) == 2


def test_recruiter_privacy_does_not_block_explicit_email_opt_in(client, monkeypatch):
    profile, _ = setup_watch(client, monkeypatch)
    profile.visibility = "not_looking"
    profile.career_preferences = {"availability": "Actively looking"}
    profile.save()
    assert client.put(URL, {"enabled": True}, format="json").status_code == 200
    process_alerts()
    assert len(mail.outbox) == 1
    profile.refresh_from_db()
    assert profile.visibility == "not_looking"
    assert profile.career_preferences == {"availability": "Actively looking"}


@pytest.mark.parametrize("change", ["missing_email", "unverified", "inactive"])
def test_account_email_requirements_are_still_enforced_at_delivery(client, monkeypatch, change):
    profile, _ = setup_watch(client, monkeypatch)
    enable(client)
    if change == "missing_email":
        profile.user.email = ""
        profile.user.save()
    elif change == "unverified":
        profile.email_verified_at = None
        profile.save()
    else:
        profile.user.is_active = False
        profile.user.save()
    process_alerts()
    assert not mail.outbox
    assert CandidateJobEmail.objects.get().state == "cancelled"


def test_expired_email_link_cannot_create_an_application(client, monkeypatch):
    from talent.models import OpportunityApplication

    profile, _ = setup_watch(client, monkeypatch, [job("backend-engineer", active=False)])
    profile.phone = "9876543210"
    profile.profile_status = "submitted"
    profile.save()
    result = client.post(
        "/api/v1/opportunities/applications/", {"opportunity_id": "backend-engineer"}, format="json"
    )
    assert result.status_code == 400
    assert not OpportunityApplication.objects.exists()


def test_explicit_reenable_can_retry_proven_unsent_failures(client, monkeypatch):
    setup_watch(client, monkeypatch)
    enable(client)
    batch = CandidateJobEmail.objects.get()
    batch.state = "failed"
    batch.attempts = 3
    batch.save()
    batch.jobs.update(email_state="failed")
    client.put(URL, {"enabled": False}, format="json")
    enable(client)
    process_alerts()
    process_alerts()
    assert len(mail.outbox) == 1
    assert CandidateRoleAlert.objects.count() == 1


def test_already_applied_and_confidential_roles_are_never_emailed(client, monkeypatch):
    from talent.models import OpportunityApplication
    from talent.role_alert_delivery import active_catalog, matches_for_email

    profile, roles = setup_watch(client, monkeypatch)
    role = roles[0]
    OpportunityApplication.objects.create(candidate=profile, opportunity_id=role["id"])
    assert not matches_for_email(role, profile)
    monkeypatch.setattr(
        discovery,
        "catalog",
        lambda: [{**role, "confidential": True}, {**role, "id": "closed-test", "closed": True}],
    )
    assert not active_catalog()


def test_cv_replacement_and_reenable_do_not_resend_old_jobs(client, monkeypatch):
    profile, jobs = setup_watch(client, monkeypatch)
    enable(client)
    process_alerts()
    Resume.objects.create(
        candidate=profile,
        version=2,
        file="synthetic-replacement.pdf",
        processing_status="completed",
        scan_status="clean",
    )
    client.put(URL, {"enabled": False}, format="json")
    enable(client)
    process_alerts()
    assert len(mail.outbox) == 1
    jobs.extend([job("new-one"), job("new-two")])
    process_alerts()
    process_alerts()
    assert len(mail.outbox) == 2
    assert mail.outbox[-1].body.count("View job & apply:") == 2
    assert CandidateRoleAlert.objects.filter(email_state="sent").count() == 3


def test_no_initial_match_stays_subscribed_and_receives_future_match(client, monkeypatch):
    profile, jobs = setup_watch(client, monkeypatch, [job(skills=["React"])])
    enable(client)
    process_alerts()
    assert not mail.outbox
    assert CandidateRoleWatch.objects.get(candidate=profile).enabled
    jobs.append(job("future-matching"))
    process_alerts()
    assert len(mail.outbox) == 1
    assert "/opportunities/future-matching?apply=1" in mail.outbox[0].body


def test_job_applied_to_after_queuing_is_omitted_before_send(client, monkeypatch):
    from talent.models import OpportunityApplication

    profile, _ = setup_watch(client, monkeypatch, [job("applied"), job("still-open")])
    enable(client)
    OpportunityApplication.objects.create(candidate=profile, opportunity_id="applied")
    process_alerts()
    assert len(mail.outbox) == 1
    assert "/opportunities/applied?" not in mail.outbox[0].body
    assert "/opportunities/still-open?" in mail.outbox[0].body


def test_accepted_message_with_lost_ack_is_held_not_duplicated(client, monkeypatch):
    setup_watch(client, monkeypatch)
    enable(client)
    transferred = []

    class LostAckConnection:
        def open(self):
            return True

        def send_messages(self, messages):
            transferred.extend(messages)
            raise TimeoutError("synthetic lost acknowledgement after transfer")

    process_alerts(LostAckConnection())
    assert len(transferred) == 1
    assert CandidateJobEmail.objects.get().state == "held"
    client.put(URL, {"enabled": False}, format="json")
    enable(client)
    process_alerts(LostAckConnection())
    assert len(transferred) == 1


def test_successful_transfer_with_quit_failure_remains_sent(client, monkeypatch):
    setup_watch(client, monkeypatch)
    enable(client)
    from django.core.mail import get_connection

    backend = get_connection()
    monkeypatch.setattr(backend, "close", lambda: (_ for _ in ()).throw(ConnectionError()))
    monkeypatch.setattr("talent.role_alert_delivery.get_connection", lambda: backend)
    process_alerts()
    process_alerts()
    assert len(mail.outbox) == 1
    assert CandidateJobEmail.objects.get().state == "sent"


def test_synthetic_preview_uses_no_candidate_record_and_sends_no_email(tmp_path):
    from django.core.management import call_command

    output = tmp_path / "synthetic.eml"
    call_command("render_candidate_job_alert_preview", output=str(output))
    assert b"View job" in output.read_bytes()
    assert not mail.outbox
    assert not CandidateJobEmail.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_unsubscribe_serializes_with_inflight_email_and_blocks_future_transfer(client, monkeypatch):
    import threading
    from concurrent.futures import ThreadPoolExecutor

    from django.db import close_old_connections, connections
    from rest_framework.test import APIClient

    profile, jobs = setup_watch(client, monkeypatch)
    enable(client)
    watch = CandidateRoleWatch.objects.get(candidate=profile)
    link = urlsplit(unsubscribe_url(watch))
    path = link.path + "?" + link.query
    batch = CandidateJobEmail.objects.get()
    entered, release, opting_out = threading.Event(), threading.Event(), threading.Event()
    transfers = []

    class Connection:
        def open(self):
            return True

        def send_messages(self, messages):
            transfers.extend(messages)
            entered.set()
            assert release.wait(5)
            return 1

    def send():
        close_old_connections()
        try:
            deliver_digest(batch.pk, Connection())
        finally:
            connections.close_all()

    def opt_out():
        close_old_connections()
        try:
            opting_out.set()
            return APIClient().post(path, {"List-Unsubscribe": "One-Click"}).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        sender = pool.submit(send)
        try:
            assert entered.wait(5)
            unsubscribe = pool.submit(opt_out)
            assert opting_out.wait(5)
        finally:
            release.set()
        sender.result(timeout=5)
        assert unsubscribe.result(timeout=5) == 200
    jobs.append(job("published-after-unsubscribe"))
    process_alerts(Connection())
    assert len(transfers) == 1
    watch.refresh_from_db()
    assert not watch.enabled


def test_preview_worker_writes_one_real_mime_digest_and_unsubscribe_stops_new_mail(
    client, monkeypatch, tmp_path, settings
):
    from email import policy
    from email.parser import BytesParser

    from django.core.mail import get_connection
    from django.core.management import call_command

    settings.APP_ENV = "local"
    settings.CANDIDATE_JOB_EMAIL_ENABLED = False
    profile, jobs = setup_watch(client, monkeypatch, [job("one"), job("two")])
    enable(client)

    def preview_connection(backend, **kwargs):
        assert backend == "django.core.mail.backends.filebased.EmailBackend"
        return get_connection(backend, file_path=str(tmp_path))

    monkeypatch.setattr(
        "talent.management.commands.run_candidate_job_alerts.get_connection", preview_connection
    )
    call_command("run_candidate_job_alerts", local_preview=True)
    call_command("run_candidate_job_alerts", local_preview=True)
    files = list(tmp_path.iterdir())
    assert len(files) == 1
    message = BytesParser(policy=policy.default).parsebytes(files[0].read_bytes())
    assert message["To"] == "synthetic@example.com"
    assert message["Subject"] == "New opportunities that match your experience | ENTER"
    assert "List-Unsubscribe" in message
    text = message.get_body(preferencelist=("plain",)).get_content()
    assert text.count("View job & apply:") == 2
    assert "Relevant skills: go" in text
    assert not mail.outbox  # File capture, never ordinary candidate SMTP delivery.
    link = urlsplit(unsubscribe_url(CandidateRoleWatch.objects.get(candidate=profile)))
    client.force_authenticate(None)
    assert client.get(link.path + "?" + link.query).status_code == 200
    assert client.post(link.path + "?" + link.query, {}).status_code == 200
    jobs.append(job("published-after-file-unsubscribe"))
    call_command("run_candidate_job_alerts", local_preview=True)
    assert len(list(tmp_path.iterdir())) == 1
