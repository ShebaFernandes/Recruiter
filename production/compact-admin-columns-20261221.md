# Compact Skills and Education columns — local review only

Prepared on top of production main 56c297ca. Not deployed. Live baseline, images,
models, migrations and existing production records are unchanged. User approval is
required before activation.

Candidates and Career Applications show up to six supported, role-relevant skills.
The projection normalizes known aliases, deduplicates display labels and suppresses
obvious metrics/tools/noise. It ranks the supplied skill list using designation,
applied role and unambiguous published role requirements; it never adds a skill
just because a job asks for it, and does not pad short supported lists. Unknown
roles retain a conservative cleaned supplied list. Ambiguous legacy applied titles
use the title-family rules rather than an arbitrary catalog job's requirements.

Education shows only the institution from the highest identifiable qualification.
It reuses deterministic Education parsing and compatible existing structured
extraction, with exact support in the current saved answer. Clear completion years
resolve equal-level qualifications; unresolved ties or institutions remain
blank rather than guessed. Secondary schools, dates, grades and descriptions
are excluded from the summary. A degree-granting business/engineering school is
retained as an institution, not confused with secondary schooling.

Both columns retain the complete original lists in escaped inert templates for
spreadsheet copying.
Following the user’s review, the View all skills and View education controls are
removed entirely. Only ranked skills and the highest institution appear in these
cells. Complete information remains on the existing detail pages. Rows remain
70 pixels while browsing. Other long cells
use the same popover instead of expanding the table row. Keyboard activation,
Escape, close, outside click, grid scrolling and resize are supported. Spreadsheet
copying uses the original complete values. Candidate detail pages retain full
original Skills and Education; existing editing APIs remain unchanged.

This is a rendering-only projection: no backfill, profile or application writes,
permission changes, new extraction, resume downloads, external providers or paid
AI calls. Existing search, filters and matching continue to use full original
stored fields. Existing/future/imported profiles use the same rendering path.
Careers viewers see their application's own fields/evidence; they gain no access
to same-email Candidate fields without the existing profile permission.

Local review uses fictional profiles in the existing isolated preview database
and only http://127.0.0.1:8010/admin/. The official current-preview launcher supplies
the safe local environment; the review-only before/after route exists only in its
local process, outside the production URL configuration. The website port remains
5174 and unfinished root work is preserved. Private local launcher/screenshots:
backups/compact-columns-preview/. Review:
http://127.0.0.1:8010/admin/compact-column-preview/

Acceptance includes alias/noise filtering, role-specific ranking, highest academic
level, date-free institution summaries, stale cache exclusion, HTML escaping,
unchanged saved rows, hidden-skill search, permission isolation, full detail pages,
complete copying and request-free popovers. Browser checks cover both real local
admin tables, six supported labels, identical 70-pixel row heights and no Skills/Education detail links. Full original information remains on detail pages.

Final local validation: 752 backend tests passed (8 existing skips), 702 frontend
tests passed, Ruff/ESLint passed, canonical build passed and all 387 asset references
resolved. Both real local admin tables show zero View all skills/View education
controls and uniform 70-pixel rows. The user's open local Candidates tab was
refreshed after confirming no inline editor was active. Local fictional profile
and application fingerprints match before/after browser checks. No production
connection, deployment, paid AI call or email was made for this feature.

Final Education clarification: only the highest qualification’s college/university
name is shown. If none is identifiable, the cell is blank, without helper text.
Original degree details stay saved and available on the detail page.
