FROM sha256:be9ed01acf5f8adf54bf010c31e31e6e6f21d89684b7720fdc87cb2a1b23df57
COPY --chown=nobody:nogroup production/source/backend/talent/candidate_import_models.py /app/backend/talent/candidate_import_models.py
COPY --chown=nobody:nogroup production/source/backend/talent/storage_cleanup.py /app/backend/talent/storage_cleanup.py
COPY --chown=nobody:nogroup production/source/backend/talent/management/commands/enforce_ancillary_retention.py /app/backend/talent/management/commands/enforce_ancillary_retention.py
USER root
RUN python -c "from pathlib import Path;p=Path('/app/backend/talent/models.py');s=p.read_text();assert 'from .candidate_import_models import' not in s;p.write_text(s+'\nfrom .candidate_import_models import CandidateImportBatch, CandidateImportRow\n')"
USER nobody
