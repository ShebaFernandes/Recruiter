# Education selected-value display consistency

The live table correctly rendered the reported diploma's university, but the
selected-value bar reused the original list intended for spreadsheet copying.
Selecting an Education cell therefore exposed degree/course/date text above the
table. Both initial selection and the post-edit refresh now use the visible
Education institution summary in that bar. Skills selection similarly shows only
the displayed shortlist. Education copying now uses only the visible college name too. Full source values
remain unchanged for search, matching, intentional edits and existing detailed
viewing. Skills copying continues to retain the original list.

The exact reported diploma + Helsinki course + Udemy bootcamp text is covered by
backend and browser-script regression tests. Only Maharaja Agrasen Himalayan
Garhwal University appears in the Education selection bar. No parser or stored
profile/application data changes are part of this fix.

Use the guarded API-only controller after the standard final source/tests/build,
exact drift, fresh backup/readback/restore and preservation gates. before.json is
copied from the staged source's production/live-baseline.json, not synthesized.
The controller preserves frontend/workers/old APIs and all records, executes pure
acceptance on every existing row, never sends emails or invokes paid AI, and
retains rollback configuration. Private fingerprints and screenshots stay outside
Git; record only allowlisted aggregate receipts after verification.

## Verified live release

Deployed source `a6f2c28cbd8345b7c0d3b67d6bab17a36844c85b` to Mumbai.
Backend: 754 passed, 8 skipped. Frontend: 703 passed. Lint, build,
manifest, fresh backup/restore and pre/post drift gates passed. Read-only
projection acceptance covered all 3,012 candidates and 63 Career Applications.
Live browser verification confirmed the reported university alone in both the
Education cell and selected-value bar, with no editor or submitted record change.
All original records and applications were preserved; no migrations or emails.
Aggregate receipts are in `production/history/enter-education-display-20261221-r1/`.
