# Automatic resume column recovery — deployed 9 December 2026

This change extends only the read-only admin fallback for missing education,
current company and current designation. It uses stored text from the latest
clean, completed uploaded resume, automatically when rendering candidate lists.
No LinkedIn/manual-review workflow, schema change, worker change or profile write
is included in this release branch.

Added explicit academic heading variants, stricter section boundaries and narrow
multiline current employer/title recovery. Multiline employers need an organization
marker; multiple current jobs, missing dates, project sections, locations and
ambiguous headers are not guessed. Nonempty saved values and candidate-edited,
pending/rejected and identity-blocked proposals remain protected. A conflicting
saved employer/title prevents combining information from different jobs.

Fallbacks are display-only; existing filters and ordering still use saved fields.
This does not guarantee extraction from every resume or repair nonempty erroneous
legacy values. Scanned resumes still depend on the existing extraction pipeline.

Validation: full backend suite 293 passed; final focused conservative-employer
regressions passed; PDF/DOCX extraction fixtures, candidate preservation, section
boundaries and local browser display verified. All 48 job IDs preserved.
Deployed as enter-automatic-resume-20261209-r1 after explicit approval. Locked drift,
encrypted backup/readback/isolated restore and post-deployment drift passed.
All 1488 candidates remained visible (198 draft, 1290 submitted). Read-only checks
verified 35 education and 12 employer/title display recoveries, with candidate-filled
answers unchanged. Stricter education boundaries intentionally exclude ambiguous
prose previously accepted. Public assets, all 48 jobs and other services were unchanged.
Evidence and rollback: /var/lib/enter-automatic-resume-20261209-r1/.
