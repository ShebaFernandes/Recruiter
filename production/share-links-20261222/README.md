# Shareable homepage links — 22 December 2026

Canonical source revision: `67e4ebb078de35cec0ba0ec3fe09fdb0d9b950fe` (PR #6).

The frontend adds `/#hire-talent` for the existing holiday hiring enquiry popup and `/#testimonials` for the existing testimonials heading. Closing the linked popup replaces its hash with `#enter-home` without a reload. Hash changes and history navigation synchronize the popup; testimonials scrolling accounts for font and page loading. Existing form, images, validation, submission and testimonial animations are retained.

Scope is three frontend source/test files plus the reviewed source manifest. The separate Admin dropdown work is excluded. Backend, Google signup, legal documents, candidate data and worker source are unchanged.

Validation: 706 frontend tests; 773 backend tests with 8 existing skips; 67 release-safeguard tests; full frontend lint; TypeScript; canonical production build on the approved builder; 387 asset references; reviewed source check; local desktop/mobile direct entry, refresh and history navigation. Credential rotation was completed separately and confirmed by the user; this release does not access or modify credentials.

Activation evidence, retained rollback image/configuration, encrypted backup/readback/isolated restore receipts and private protected-record fingerprints are kept on the production host under `/var/lib/enter-share-links-20261222-r1/`. No credentials, candidate data or private backup contents belong in Git.

Activation passed. The frontend image is `sha256:b25c6ba9eae546ee86fdc04dec6b84b30c5e4fd3c1a4a78c4e43e97cadaea3b6`. Lock-held staged runtime configuration parity, pre/post drift, signup readiness, protected-record preservation and unchanged backend/worker identities passed. Independent final drift passed. Live browser verification confirmed hiring open/close-to-home and testimonials positioning without a popup.
