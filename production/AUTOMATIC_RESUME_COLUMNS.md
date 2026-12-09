# Automatic resume column recovery — local preparation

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
Production was not changed. Prepared from main 9ec5f4c on an isolated branch.
