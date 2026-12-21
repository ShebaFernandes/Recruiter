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
