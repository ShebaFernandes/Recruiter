import logging

from rest_framework.exceptions import Throttled, ValidationError
from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)
ROUTES = {
    "/api/v1/candidate/profile/": "profile_edit",
    "/api/v1/candidate/profile/submit/": "profile_submit",
    "/api/v1/candidate/resumes/": "resume_upload",
}
FIELDS = {
    "full_name",
    "email",
    "phone",
    "current_company",
    "total_experience",
    "current_salary_lpa",
    "expected_salary_lpa",
    "notice_period_days",
    "career_preferences",
    "work_preferences",
    "meaningful_work",
    "detail",
    "submission_accepted",
    "submission_version",
    "non_field_errors",
}
CODES = {
    "required",
    "blank",
    "null",
    "invalid",
    "max_length",
    "min_length",
    "max_value",
    "min_value",
    "max_digits",
    "max_decimal_places",
    "max_whole_digits",
    "unique",
}


def validation_codes(value):
    if isinstance(value, dict):
        return {code for item in value.values() for code in validation_codes(item)}
    if isinstance(value, list):
        return {code for item in value for code in validation_codes(item)}
    return {value if value in CODES else "validation_error"}


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    request = context.get("request")
    route = ROUTES.get(getattr(request, "path", ""))
    if response is not None and route and isinstance(exc, ValidationError):
        codes = exc.get_codes()
        fields = codes if isinstance(codes, dict) else {"non_field_errors": codes}
        for field, errors in fields.items():
            for code in sorted(validation_codes(errors)):
                logger.warning(
                    "candidate_validation route=%s field=%s validation_kind=%s",
                    route,
                    field if field in FIELDS else "other",
                    code,
                )
    if response is not None and isinstance(exc, Throttled):
        wait = max(1, int(exc.wait or 1))
        response.data = {
            "detail": f"Too many requests. Please try again in {wait} seconds.",
            "code": "rate_limited",
            "retry_after": wait,
        }
    return response
