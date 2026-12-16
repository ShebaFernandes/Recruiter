# Rules-only extraction deployed and verified — 16 December 2026

**COMPLETE for new Candidate and Career Application uploads.** Current Designation, Education and relevant Skills were independently populated and rendered in both production Admin sections. Gemini remains disabled; historical resumes were not reprocessed.

## Exact release

- Application source: `794318d402733a12e225bb5f167f1c7bdd507201`.
- Final production binding: `38303902`; unchanged validated warm core `1e3f191` and unchanged native adapter function bodies.
- Active API: `enter-mumbai-test-backend-hybrid-warm-1`, container `55dba4a76b19116af37e8fbac074493d97cfd22bc20862f6ffc2d8b31385bb41`, image `sha256:8ec3d16eb40367ae5ec917f54465bc8afea1372fcf29b94fb5907f6a96a21f8f`.
- Resume worker: `sha256:be9ed01acf5f8adf54bf010c31e31e6e6f21d89684b7720fdc87cb2a1b23df57`, unchanged container/start time; 640 MiB, one CPU, 64 PIDs and ten-second health timeout retained.
- Job-alert worker: `sha256:8b202812299f94ea74a4b6d5170524939e39dd08b862464ee33c64dfcb79395c`, unchanged container/start time.
- Old API `4bcfc869198b…` remains healthy and configured for rollback and existing backup/SQL-monitor targets. It was never stopped. No image build or transfer; no new infrastructure or resource increase.
- Schema leaf 0078 remains applied. Migrations 0075–0078 and successful worker stages were **not repeated**. Frontend, catalog, unrelated services and restored original approval policy remain unchanged.

## Genuine approval and recovery

Dikshita's 16 December 10:25 IST approval was supplied with the attached specific one-page document and explicit 10:22 request. Preserved the screenshot/PDF privately, verified their hashes, and recorded the original-policy approval reference `ENTER-RECOVERY-20261215-R1`, exact backup/ledger digests and unchanged expiry 16 December 17:00 UTC / 10:30 pm IST. Installed `prepare_recovery` passed; the revoked Sheba approval was not used and no policy amendment was made.

A fresh current operational backup satisfied its existing two-hour freshness gate. Separately, the explicitly approved historical backup was fully streamed and checked; its timestamp was not substituted for fresh operational evidence. Initial verifier adaptation was rejected by automatic review; the safe replacement retained both checks and did not weaken freshness.

Approved backup: `postgres/hourly/2026/12/15/170030-fc6415ed7da94be7a09436628b7e6cab.dump`, SHA256 `06db29ea8f24916beb45d4ca8eca9ed87ed8eeec4cbbc33b856d43f2653eb836`, 15,262,271 bytes. Independent ledger SHA256 `4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945`; complete prior-independent/current-deletion union verified, ledger younger than 45 minutes.

The existing recovery service ran once, 05:01:20–05:01:47 UTC, **27.5 seconds**. Checksum/readback, isolated restore, deletion quarantine (all restored accounts disabled), integrity and temporary scratch cleanup passed. Live container IDs/start times stayed unchanged. New genuine receipt has `deletion_reconciled=true`, matching digests and `verified_at=1797397307.9094846`; no timestamp was fabricated. Older unrelated scratch container from 8 December was preserved. Production monitor returned success after recovery.

## Gates, rehearsal and native handover

Latest GitHub main was read (`a801a11e`); fresh canonical/source/catalog/config drift passed before activation. Retained validated artifacts rather than rebuilding. Closed the remaining deployment binding gap using the tested complete-sequence contract. Local fixtures initially omitted native monitor-state and health-receipt attributes; these failures were retained, fixture parity corrected, and a missing-state rejection guard added before traffic. No production API retry resulted from those local failures.

Final local binding rehearsal passed all three scenarios: complete switch/upload/Admin/baseline; rollback preserving records/workers; forced post-upload failure with independent rollback. **1,256 HTTPS requests, zero failures**. Same cached AMD64 API and exact production proxy binary; local async worker uses the previously verified native-ARM dependency-parity fixture because ARM emulation cannot load the AMD64 worker within the unchanged child address-space limit. No new native worker acceptance claim is made. Controller tests **290 passed**, Ruff and canonical check passed (48 jobs, 991 files).

Native production baseline exceeded five minutes with green monitoring, idle queue, valid backups, 28 holds, preserved flags, resource headroom and immediate drift checks. Exactly one API activation attempt ran. Both slots remained running; traffic changed only after six successful native checks from the **same new container**:

`0.392389, 0.342828, 0.312059, 0.286638, 0.296402, 0.332027 seconds`.

Median **0.322043 s**, maximum **0.392389 s**, below the unchanged strict five-second gate and ten-second timeout. Actual proxy mount/config readback, graceful reload, public and private HTTP/1 + HTTP/2 probes passed. Proxy admin remained off. Eight backend routes target the verified new slot. No rollback or automatic retry was needed in production.

## Fresh production extraction evidence

Authenticated/CSRF application-view dispatch ran inside the new production API using **real production private storage, ClamAV, queue and asynchronous resume worker**. Synthetic email delivery was held in the verifier's scoped process, not by changing live mail settings. Public TLS availability was checked separately; this is not a claim of a browser-driven frontend upload or TLS POST.

| Record | Current Designation | Skills | Education |
| --- | --- | --- | --- |
| Candidate 2982, Resume 3149 / job 3138 | Backend Engineer | Python, Django, PostgreSQL, Docker | Bachelor of Technology in Computer Science · Example University · 2019 |
| Career Application 60, Resume 3150 / job 3139 | Financial Analyst | Financial Modelling, Risk Management, QuickBooks, Credit Analysis | MBA in Finance · Example Business School · 2019 |

Candidate upload returned **202 in 0.744 s**; Career upload **201 in 1.173 s**. Asynchronous completion **7.724 s**. Both files clean/completed, original SHA256 matched, separate owner/version associations verified despite the same synthetic email. Entered company answers remained unchanged. Both production Admin lists returned **200** and rendered all three expected fields.

Authorised review URLs: [Candidate](https://enter.careers/admin/talent/candidateprofile/2982/change/) and [Career Application](https://enter.careers/admin/talent/careerapplication/60/change/). Labelled synthetic records are retained for audit; temporary test tokens were revoked and the new Admin test session flushed. No existing staff last-login value changed. New synthetic notification 70 remains held; all 28 historical notices remain held and unsent. No external test email or Gemini request occurred.

Existing Candidate field fingerprints unchanged; existing Career field fingerprints and historical resume file/version/scan/processing metadata unchanged. No unexplained deltas or deleted profiles. No historical failed job retry, database restore over production, schema reversal, resume deletion or notification release.

## Final independent production health

Final drift passed **05:19:15 UTC / 10:49:15 IST**, including exact active/standby images and source hashes, frontend assets, catalog, worker hashes/limits, all eight routes, monitor-file hashes, Compose, gateway and backup verifier. Verified active and old API, both workers, public website/readiness/CSRF/Admin login healthy. Synthetic jobs independently read back completed; migration leaf 0078, AI usage ledger unchanged at one historical row, all four AI/paid/external switches false for API/resume worker.

Completed observer: **284 public HTTP requests, zero failures**, no proxy/502 errors, no monitor stop. CPU mean **14.52%**, transient peak **81.48%**; existing saturation/admission limits were not changed and no stop condition triggered. Minimum available memory **5,117,091,840 bytes (4.77 GiB)**; minimum free disk **25,736,638,464 bytes (23.97 GiB)**. Current load at final health observation **0.426**. API remains 512 MiB/one CPU. Normal monitoring and backup services remain; only the temporary deployment observer ended and its exclusive lock was confirmed released.

Rollback path remains verified: healthy original API, original Compose/gateway bytes and rollback journal retained privately. Restore traffic gracefully through the validated controller if separately required; do not remove the old API, reset attempt markers, reverse migrations or restore the live DB. Private evidence: `/var/lib/enter-warm-api-activation-20261216-r1/` and `/var/lib/enter-dikshita-isolated-recovery-20261216-r1/`.

## Remaining scope

Rules-only extraction applies to **new uploads**. Existing blank/inaccurate fields are not automatically backfilled. Ambiguous evidence may correctly remain blank or reviewable. Gemini remains a separate future consent/privacy/budget pilot; historical batch reprocessing remains separately authorised and production-write guarded. LinkedIn is not enabled. Protective snapshot and rollback retention requirements remain intact.

Machine-readable evidence: `rules-only-deployed-20261216.json`. Updated `live-baseline.json` records actual verified active and standby roles, retaining the previous stopped release as historical evidence. No GitHub main push or additional deployment is part of this completion.
