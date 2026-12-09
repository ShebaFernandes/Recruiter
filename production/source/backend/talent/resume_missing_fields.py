"""Evidence-supported, missing-only recovery shared by uploads and backfill."""
from types import SimpleNamespace

from .admin_resume_columns import resume_column_values

FIELDS = ('education', 'current_company', 'headline')


def missing_resume_fields(profile, resume, extracted=None):
    data = resume.extracted_data if extracted is None else extracted
    proxy = SimpleNamespace(
        candidate_id=resume.candidate_id, processing_status='completed',
        scan_status=resume.scan_status, extracted_data=data,
    )
    return resume_column_values(profile, proxy)


def supplement_upload(profile, resume, extracted):
    """Add evidence only for blank proposals and blank saved answers."""
    recovered = missing_resume_fields(profile, resume, extracted)
    for field, value in recovered.items():
        if not extracted.get(field):
            extracted[field] = value
