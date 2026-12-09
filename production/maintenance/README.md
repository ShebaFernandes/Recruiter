# Candidate column cleanup

`clean_candidate_columns.py` is a manually invoked data-maintenance tool, not a migration or an automatic startup job. It defaults to a read-only dry run and never calls an AI provider.

It removes contact/project URL fragments from skills and education, obvious work prose from education, and work-mode placeholders from employer fields. It only changes fields equal to their saved extraction baseline and not marked candidate-edited. Latest resumes must be clean, completed and identity-compatible. Application answers are never inferred. Ambiguous or missing information remains unresolved.

Before applying: check production drift, hold the deployment lock, and save/verify a private recovery copy. Each changed record also stores before/after values in the source resume's `_column_cleanup_history`; raw extraction remains intact. Restoring a journal must check that the current value still equals the journal's after value so subsequent candidate updates are preserved. Never commit recovery files or manually reviewed candidate evidence.

9 December 2026: cleanup applied to production with a verified private recovery copy under `/var/lib/enter-candidate-column-cleanup-20261209-r1/`. No application release, job catalog, or frontend changes were made. Future extraction quality improvements require a separate tested application release; this maintenance tool does not prevent new extraction errors.
