# Deployed baseline publication — 16 December 2026

This clean publication synchronises the accepted deployed state recorded by `5527a9ba`, without publishing the entire preparation branch or activating any service.

Started from remote main `a801a11ec800e8c95088fa9731f8af2814ed2a75`. Published the exact deployed canonical backend, its dependency/security build inputs, additive already-applied migrations/tests, final baseline/evidence and required read-only drift/controller dependencies. All backend bytes and the live baseline match `5527a9ba`; fresh production drift passes. The app source revision remains `794318d402733a12e225bb5f167f1c7bdd507201`.

Excluded undeployed edge/watchdog operations, prepared recovery-policy amendment files, unrelated preparation plans, the unactivated frontend security Dockerfile and frontend lockfile changes. Kept remote-main frontend/build tree unchanged. Reviewed manifest reflects only that explicit source selection; backend image/source pins were not reset. No credentials or real resume files are included; staged credential-pattern scan was clear.

GitHub API confirmed no repository webhooks, no rulesets, no protected main rule and only the canonical source-check workflow, which has no deployment step. Read-only host assessment found no scheduled Git pull/fetch, webhook or Actions runner indicator; no active local Git hooks. Publication commit uses `[skip ci]` to avoid an unnecessary workflow run. Push must be ordinary fast-forward, never force or branch-protection bypass. GitHub ref and production drift must be rechecked after push.

Validation: production source check (48 jobs/991 files), four source-guard tests, 43 existing mocked hybrid/consent/budget/protection tests in a disposable local PostgreSQL database, and fresh live drift. Existing native/runtime/UI build evidence remains applicable; no image rebuild or production stage was repeated. Gemini remains disabled; no production configuration, recovery policy, worker or historical record is changed by publication.
