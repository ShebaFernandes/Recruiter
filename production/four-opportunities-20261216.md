# Four approved opportunities — 16 December 2026

Prepared from latest GitHub main `77b4e8abe762cd04f590f605c5e819264e5384dc`, after its complete live drift gate passed. Reviewed source revision: `2482558ca40e5668255fc6b679f755df03e1f238`.

Adds Lead HR (Leadership), Founding Data Engineer (Founding & 0→1), Data Engineer - II (Engineering), and Senior Machine Learning Engineer (AI & ML). All 48 existing catalog objects are unchanged. Retains the supplied descriptions and discussion bullets, including the corrected 25 LPA founding salary and previously confirmed Bengaluru/experience/work-mode details. No company or unspecified salary was added.

The existing Admin represents these as a source catalog. Updates the reviewed role catalog, publication manifest, restoration contract and lightweight route IDs. A per-record heading override preserves the supplied suitability heading for the new jobs while retaining the existing detail structure and typography. Full-time and Founding Team remain visible in the supplied metadata line.

Validation: 688 frontend tests; 520 backend tests passed and 8 skipped; frontend lint, standard production build, asset checks (387 references, none missing), source guard (52 jobs/991 files), four source-guard tests. Native isolated backend image verified every source hash and all four serializer/application choices.

Runtime images are minimal layers on the exact verified active API and frontend images. The API changes only `talent/data/public_opportunities.json`; all extraction code/runtime dependencies remain byte-for-byte unchanged. The frontend contains a fresh build from the canonical source. No migration, environment, gateway, resource-limit, worker, monitoring or backup-policy change is included. Rollback retains the original images and exact Compose bytes.

The separate job-email worker retains its own 48-job catalog and no shared catalog mount. It is not replaced or updated, so its publication scan does not see the four additions. Historical notification holds and all AI/paid/external-processing switches remain untouched.

Private operational evidence: `/var/lib/enter-four-jobs-20261216-r1/`. Activation passed. Independent final production comparison passed every source, public-asset, catalog, active/standby API, worker, gateway, Compose and monitoring check at 2026-12-16T07:33:56.681831+00:00. The active API and frontend alone changed images. The frontend has no Docker health check; its verifier uses nginx validation and three consecutive HTTP responses with the exact reviewed index hash, after a bounded startup wait. Earlier failed attempts were rolled back and the original baseline independently reverified; private attempt records are retained. No source rebuild or full test rerun was needed to correct the verifier.


## Requested follow-up correction

Release `enter-four-jobs-20261216-r2`, source `2e8e5ba88f3253e8eefe8a60d359c8e63af9f135`, removes the repeated metadata prefix from the description body of the four new roles. Data Engineer - II now has 2+ Years experience and 25 LPA compensation. The structured overview remains. Exact scope comparison confirmed that all other job fields and all original 48 jobs are unchanged. Focused navigation/restoration checks (20 tests), production build/assets, source and live drift checks passed; the full suites were not repeated for this data-only correction. Final independent verification passed at 2026-12-16T07:41:47.615779+00:00. No workers, runtime settings, migrations, Gemini flags or historical notifications changed. Private evidence: `/var/lib/enter-four-jobs-20261216-r2/`.
