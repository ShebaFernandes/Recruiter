from django.urls import path

from . import (
    candidate_intelligence,
    candidate_views,
    career_views,
    google_views,
    hiring_views,
    intelligence_views,
    legal_views,
    opportunity_views,
    recruiter_interactions,
    resume_sharing,
    support_views,
    views,
)

urlpatterns = [
    path("shared-resumes/<str:token>/", resume_sharing.shared_resume, name="shared-resume"),
    path(
        "intelligence/candidates/<int:candidate_id>/interactions/",
        recruiter_interactions.interactions,
    ),
    path("candidate/engineering/skills/", candidate_intelligence.skill_claim),
    path("intelligence/extraction-jobs/<int:job_id>/review/", intelligence_views.review_extraction),
    path("candidate/engineering/", candidate_intelligence.evidence),
    path("candidate/engineering/jobs/<int:job_id>/retry/", candidate_intelligence.retry),
    path("candidate/engineering/projects/<int:project_id>/", candidate_intelligence.project),
    path("intelligence/search/<int:intent_id>/clarify/", intelligence_views.clarify_search),
    path("intelligence/sources/<int:source_id>/", intelligence_views.source_detail),
    path("intelligence/candidates/<int:candidate_id>/sources/", intelligence_views.add_source),
    path("intelligence/candidates/<int:candidate_id>/findings/", intelligence_views.add_finding),
    path("intelligence/search/interpret/", intelligence_views.interpret_search),
    path("intelligence/search/execute/", intelligence_views.execute_search),
    path("intelligence/catalog/", intelligence_views.catalog),
    path("intelligence/candidates/", intelligence_views.candidates),
    path("intelligence/candidates/<int:candidate_id>/", intelligence_views.profile),
    path("intelligence/assertions/<int:assertion_id>/verify/", intelligence_views.verify),

    path("auth/google/config/", google_views.configuration),
    path("auth/google/readiness/", google_views.signup_readiness),
    path("auth/google/documents/<str:purpose>/", google_views.signup_document),
    path("auth/google/start/", google_views.start),
    path("auth/google/callback/", google_views.callback),
    path("auth/google/pending/", google_views.pending),
    path("auth/google/complete/", google_views.complete),
    path("auth/google/link/start/", google_views.link_start),
    path("auth/google/link/confirm/", google_views.link_confirm),
    path("auth/google/reauth/", google_views.reauth_start),
    path("opportunities/applications/", opportunity_views.apply),
    path("careers/applications/", career_views.career_application),
    path("legal/documents/", legal_views.legal_documents),
    path("candidate/legal/accept/", legal_views.accept_terms),
    path("candidate/activity/", legal_views.renew_activity),
    path("health/", views.health),
    path("health/ready/", views.readiness),
    path("support/employee-transition/", support_views.employee_transition_enquiry),
    path("hiring/enquiries/", hiring_views.hiring_enquiry),
    path("auth/csrf/", views.csrf_token),
    path("auth/signup/", views.signup),
    path("auth/login/", views.login),
    path("auth/logout/", views.logout),
    path("auth/me/", views.me),
    path("auth/verify-email/", views.verify_email),
    path("auth/resend-verification/", views.resend_verification),
    path("auth/password-reset/request/", views.request_password_reset),
    path("auth/password-reset/confirm/", views.confirm_password_reset),
    path("candidate/account/", views.delete_candidate_account),
    path("candidate/visibility/resume/", views.resume_candidate_visibility),
    path("candidate/profile/", views.candidate_profile),
    path("candidate/profile/submit/", views.submit_candidate_profile),
    path("candidate/work-experiences/<int:experience_id>/", candidate_views.edit_employment),
    path("candidate/work-experiences/<int:experience_id>/restore/",
         candidate_views.restore_archived_employment),
    path("candidate/photo/", candidate_views.candidate_photo),
    path("candidate/resumes/", views.resume_upload),
    path("candidate/resume-status/", candidate_views.processing_status),
    path("candidate/resumes/<int:resume_id>/review/", candidate_views.review_resume),
    path("candidate/resumes/<int:resume_id>/preview/", candidate_views.preview_docx),
    path("candidate/resumes/<int:resume_id>/confirm-ownership/",
         views.confirm_resume_ownership),
    path(
        "candidate/resumes/<int:resume_id>/retry/",
        views.retry_resume_processing,
    ),
    path("resumes/<int:resume_id>/download/", views.resume_download),
    path("projects/", views.projects),
    path("projects/<int:project_id>/", views.project_detail),
    path("projects/<int:project_id>/candidates/", views.project_candidate),
    path(
        "projects/<int:project_id>/candidates/<int:candidate_id>/",
        views.project_candidate,
    ),
    path("searches/", views.searches),
    path("searches/<int:search_id>/answer/", views.search_answer),
    path("searches/<int:search_id>/results/", views.search_results),
    path("candidates/<int:candidate_id>/", views.candidate_detail),
    path("candidates/<int:candidate_id>/status/", views.candidate_status),
    path("candidates/compare/", views.candidate_compare),
    path("notifications/", views.notifications),
    path("notifications/<int:notification_id>/read/", views.notification_read),
]


# Approved candidate-only additions after the live 0063 schema.
from . import candidate_discovery, job_alert_unsubscribe

urlpatterns += [
    path("candidate/recommendations/", candidate_discovery.recommendations),
    path("candidate/resume-feedback/", candidate_discovery.resume_feedback),
    path("candidate/role-watch/", candidate_discovery.role_watch),
    path("candidate/job-alerts/unsubscribe/", job_alert_unsubscribe.unsubscribe),
]


from . import job_publishing

urlpatterns += [
    path("opportunities/published/", job_publishing.public_jobs),
    path("opportunities/preview/<slug:reference>/", job_publishing.preview_job),
]
