"""Default to an aggregate dry run; never enqueue processing or send mail."""
from collections import Counter

from django.core.management.base import BaseCommand
from django.db import transaction

from talent.candidate_experience import resume_identity_issue
from talent.models import CandidateProfile
from talent.resume_missing_fields import missing_resume_fields


class Command(BaseCommand):
    help = 'Recover only missing resume fields on submitted profiles; dry run unless --apply.'

    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true')

    def handle(self, *args, **options):
        counts = Counter()
        ids = CandidateProfile.objects.filter(profile_status='submitted').values_list(
            'pk', flat=True) 
        for pk in ids.iterator():
            with transaction.atomic():
                query = CandidateProfile.objects
                if options['apply']:
                    query = query.select_for_update()
                profile = query.get(pk=pk)
                if profile.profile_status != 'submitted':
                    continue
                counts['profiles'] += 1
                resume = profile.resumes.order_by('-version', '-pk').first()
                if (not resume or resume.processing_status != 'completed'
                        or resume_identity_issue(resume, profile)):
                    continue
                # Preserve edits/pending conflicts from every version, not just the latest.
                protected = set()
                for data in profile.resumes.values_list('extracted_data', flat=True):
                    protected.update(data.get('_candidate_edited_fields') or [])
                    protected.update(data.get('_pending_fields') or {})
                values = {k: v for k, v in missing_resume_fields(profile, resume).items()
                          if k not in protected}
                for field in ("education", "current_company", "headline"):
                    if field in values:
                        counts[field] += 1
                    elif not getattr(profile, field):
                        counts["unresolved_" + field] += 1
                if options['apply'] and values:
                    for field, value in values.items():
                        setattr(profile, field, value)
                    profile.save(update_fields=list(values))
        self.stdout.write(('APPLIED ' if options['apply'] else 'DRY RUN ') + str(dict(counts)))
