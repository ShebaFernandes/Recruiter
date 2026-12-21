# Import Education boundary fix — deployed 21 December 2026

Based on production main `13e25e41`. The only application change is the bounded
PDF/DOCX importer parser: Education ends at a clearly labelled CTC, salary,
compensation, notice-period or availability block. Those values are still detected
in their existing fields. Ordinary academic prose and institutions containing
salary/compensation wording are preserved. No existing profile, application, import
preview, original resume or stored extraction is rewritten.

The reported synthetic PDF now produces only its degree, institution and dates in
Education. New regression coverage includes 22 PDF/DOCX label/layout cases, separate
salary/notice extraction, academic-name/prose false-positive protection and final
profile persistence with mail prohibited and no application creation.

The guarded API-only release retains the Google credential mount, frontend, both
workers and previous API services. It requires the existing source/drift, fresh
backup/readback/isolated restore, runtime parity, protected-data fingerprints,
read-only parser acceptance and post-handover checks. No migrations, imports or
emails are part of deployment. The old synthetic preview remains unchanged; a new
live upload preview is required to exercise the fix after activation.

Verified preparation: 721 backend passed (8 existing skips), 699 frontend passed,
Ruff/ESLint passed, canonical build passed and all 387 asset references resolve.
The unchanged Christmas modal scroll assertion failed once in the first frontend
run, then passed in isolation and in the full rerun; no frontend source was changed.
Exact pre-deployment production drift passed. The supplied synthetic PDF was also
parsed locally with clean Education and unchanged 18/24 LPA and 30-day values.


## Verified deployment

Release `enter-import-education-20261221-r1` is live from canonical source `f848286e4955640342ec181a80a4b9d9d5a199ad`; the dependency-free acceptance controller correction is `a8b97eff`. The same synthetic PDF passed a fresh live scan/extraction preview with clean Education and separate salary/notice fields. No import was confirmed and no profile/application or email was created. All existing protected rows, including the original preview, passed post-test preservation checks. Final independent drift passed. Both workers, frontend, Google mount and migrations remain unchanged. Public receipts are retained in `../history/enter-import-education-20261221-r1/`.
