# Missing resume fields — deployed 9 December 2026

Based on GitHub main 2be4d3e47b8d95f30cb0a75733cbf76ff623ee8b.

Scope: blank education/current company/designation only. Academic heading spacing,
combined headings, inline education, independent academic columns and explicit
current-job delimiter/column layouts now have shared recovery. New uploads run
recovery before the existing protected merge; existing admin fallback uses it too.
No LinkedIn fetching, frontend changes, application changes or external AI calls.

`recover_missing_resume_fields` defaults to aggregate dry run. A future authorized
`--apply` fills only blank fields on submitted profiles, rechecks each profile in
its transaction, excludes unsafe/incomplete/identity-blocked sources and honors
candidate edits and pending conflicts from every resume version. No emails or
resume-processing jobs are enqueued. Repeat application is idempotent. Do not run
apply in production until separately authorized with drift and backup checks.

Read-only audit of all 1,290 submitted production profiles:
- 195 missing education fields: 79 supported recoveries, 116 unresolved.
- 164 missing current company fields: 38 supported recoveries, 125 unresolved,
  one protected field.
- 161 missing designation fields: 38 supported recoveries, 123 unresolved.
Counts are fields, not distinct people. The audit loaded proposed functions only
in a disposable read-only analysis process, without replacing deployed files.
Unresolved is not proof of absence: remaining layouts may need further extraction
work or candidate confirmation. Never call a past employer current or fabricate
missing degrees. Job applications must remain actual application records.

Validation: 311 backend tests passed; focused lint and production source contract
passed (48 stable jobs). Synthetic tests cover PDF/DOCX text extraction, real
upload persistence, admin rendering, dry-run/apply/idempotency, earlier candidate
edits, drafts, ambiguous current jobs and cross-section contamination.
Local preview updated only after checking scoped files against the prior commit;
unrelated local LinkedIn workflow and root development edits were retained.
Approved local admin remains http://127.0.0.1:8010/admin/.

Authorized release: enter-resume-backfill-20261209-r1.
Evidence and rollback: /var/lib/enter-resume-backfill-20261209-r1/.
Drift, fresh encrypted off-host backup/readback/isolated restore and final activation
checks passed. Backend and resume worker use independent overlays on their exact
previous image bases; frontend, OAuth, analytics, all 48 jobs and other services
were preserved. Runtime upload recovery, protected-answer behavior, worker
availability and admin rendering passed.

Backfill committed 155 missing field values on 112 profiles: 79 education,
38 company, 38 designation. All 1,290 submitted profiles were checked; all 1,489
current candidates remain visible. Atomic before/after verification confirmed
that nonempty fields and all unrelated fields were unchanged. Repeat dry run
found no further supported recoveries. Remaining: 116 education, 126 company
(including one protected field), 123 designation; these were not guessed.
Private audit contains only candidate IDs, field names and before/after hashes.
No resume text or candidate details were exported or committed.

