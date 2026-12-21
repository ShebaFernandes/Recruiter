# Approved compact Skills and Education deployment

Deploy the reviewed canonical display from codex/compact-admin-columns, on top of
production main 56c297ca. User approval covers Candidates and Career Applications:
ranked supported skills, only the highest qualification's college/university name,
no View all skills / View education controls, preserved original answers, search,
matching and applications, and no emails.

The API-only controller clones the current backend-candidate-cleanup runtime and
private read-only Google credential mount, preserving the frontend, workers,
standby/old APIs, jobs and all original services. It never executes candidate
corrections, reprocessing, imports, publication, mail or migrations. Existing row
fingerprints cover profiles, full resumes, work history, applications, accounts,
memberships, import receipts and notification records. Snapshotting happens inside
a read-only consistent transaction and returns only private fingerprints.

Required gates: exact canonical manifest, final local tests/build, current live
drift, fresh encrypted backup/readback/isolated restore, resource checks, exact
runtime/mount parity, built-image source hashes, pure synthetic no-AI/no-mail
acceptance, preserved-row verification before handover, warm gateway activation,
public health, unchanged original services, and independent final drift. A failed
handover restores the previous gateway and Compose configuration. No old service
or data is deleted. Attempt receipts prevent blind reruns.

Private deployment evidence belongs in /var/lib/enter-compact-columns-20261221-r1/.
Only allowlisted aggregate receipts and the verified public live baseline may be
recorded in Git. Candidate contents, data fingerprints, credentials and screenshots
remain excluded. Browser acceptance must inspect both actual production tables
without creating synthetic production profiles/applications or submitting edits.


## Verified deployment

Release source ba17c6a324f13792ef8fc533781f9f70d894696a; image
sha256:0975f1995627a709fb33a11cbb7773eebe71ea60e3a627f8420994ab04982457.
All guards passed on the first activation. Before traffic switched, projections
rendered all 3,012 Candidate and 63 Career rows in a read-only transaction. Original
row fingerprints remained intact, including 3,816 Opportunity applications.
753 backend tests (8 skips), 702 frontend tests, lint/build/assets, fresh verified
backup/restore, runtime parity and exact drift passed. Browser checks confirmed the
approved presentation in both live tables, the complete 500-row Candidate page,
uniform 70-pixel rows, no Skills/Education controls and original hidden-skill search.
No data changes, paid AI, migrations, imports or emails occurred. Frontend, workers,
Google mount, old APIs and original 54 source jobs are preserved. Aggregate receipts
are in production/history/enter-compact-columns-20261221-r1/; private recovery and
preservation evidence remains in the release directory on Mumbai.
