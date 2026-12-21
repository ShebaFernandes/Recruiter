# Confirmed blank-field corrections and readable admin cells — 21 December 2026

Prepared from production main a0395c3c. The private audit covered 3,012 profiles;
findings are not a permission to replace saved answers. Private plan/receipts and
candidate details remain outside Git in restricted backups and server evidence.

The operations helper accepts only current_company, headline and education for
explicitly reviewed blank fields. It requires unchanged full-profile and latest
resume digests, current exact text evidence, the same evidence-bound admin
supplement, and no edit/pending/rejection markers across any resume version or
admin history. Opaque admin history blocks changes. Existing nonblank answers are
never overwritten. Row locks and one transaction protect validation through save.
Updates bypass save hooks and preserve timestamps, consent, status, resumes and
applications. No extraction, import, account creation or mail is invoked.

A private review selected 31 blank fields in 29 profiles. Ambiguous role headers,
company/title mixtures, coursework, nonblank disagreements, partial unsupported
Education and all protected edits remain untouched. No private IDs or values are
committed. Fresh live validation must still pass; stale/conflicting rows are skipped.

Candidate spreadsheet values wrap, with three-line previews and accessible
Show more / Show less controls for longer cells. Expansion is read-only and makes
no requests. Resizing, copying and existing edit controls remain supported. Default
rows stay compact. Existing Career applications share the presentation improvement;
their saved data is unchanged. Both backend assets use updated cache versions.

The API-only deployment controller clones the exact live API runtime and Google
mount, preserving frontend, both workers, old APIs, source jobs and all business
rows. It requires reviewed source/manifest, tests/build, exact live drift, a fresh
verified backup/readback/isolated restore, image runtime parity, source/asset
checks and protected-data fingerprints before handover. Data corrections are a
separate guarded operation after UI deployment, with private before/after receipts.
Rollback retains the prior API and backup. No migrations run.

## Verified live result

Deployed from `8efb6d9f72f3b39769a20179590efe0976d7a49a`, image
`sha256:f1d7fca94ba30810d4efe6458983210568ec3c17918d1ced0b77b2310fb6ce73`.
All 31 selected fields in 29 profiles passed fresh guards and were applied; zero
were skipped. Only approved blanks changed. All 3,012 profiles, 63 Career and 3,816
Opportunity applications remain. No emails were sent. Known edits, nonblank answers,
uncertain findings, resumes, work history, timestamps, accounts and memberships were
preserved. Live UI checks verified wrapping, full expansion and keyboard collapse.
735 backend tests passed (8 existing skips), 702 frontend tests passed, canonical
build and 387 asset references passed. Exact drift, fresh verified backup/restore,
source/runtime parity and post-release integrity checks passed. The initial
preservation-probe naming error stopped before building or touching traffic and was
fixed in a controller-only commit, with unchanged baseline verification before retry.
Private receipts and recovery information remain on Mumbai in the release directory;
only explicitly validated aggregate receipts are checked into production/history.
