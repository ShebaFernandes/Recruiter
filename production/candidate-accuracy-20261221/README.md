# Submitted candidate Admin accuracy preview — 21 December 2026

Scope: all 2,628 submitted profiles present at the read-only comparison. Counts can
change as candidates submit. No candidate records or email settings were modified
by this preview. Private row-level evidence stays on the production host.

## Display projection (all submitted profiles)

| Column | Before | Projected after | Interpretation |
| --- | ---: | ---: | --- |
| Education institution | 1,993 visible in initial 2,627-person audit; 1,994 in refreshed 2,628-person comparison | 1,950 | 1 blank recovered; 9 changed to completed institutions; 45 ongoing-only labels removed; display count alone is not an accuracy score. |
| Current company | 2,382 nonblank in initial audit | unchanged by display release | Historical evidence review is separate. |
| Current designation | 2,295 visible in initial audit | unchanged by display release | Historical evidence review is separate. |
| Top skills | 2,224 show six in refreshed audit | up to five; 2,608 nonblank projected | 2,568 summaries change; complete saved skills remain available for search and matching. |

The proposed release changes only Admin presentation. It does not reprocess CVs,
call paid AI, change saved skills or alter permissions. New profiles use the same
display path. Education is blank when a completed highest qualification cannot be
established conservatively.

## Historical correction preview

Stored hybrid extraction found a single explicit current CV role in 1,136 of
2,627 profiles at the first snapshot. Of those, 1,050 company values and 915
designation values agreed with the CV. Seventy nonblank company values and 206
nonblank titles disagreed, affecting 245 unique profiles. They require human
review: a CV may be stale or the saved answer may be candidate-confirmed.

Strict guards found 3 blank company and 14 blank title fields potentially
recoverable from explicit current CV roles, across 17 profiles. Thirteen other
blank company fields and one blank title field were protected by candidate or
administrator activity. The proposed automatic batch must be refreshed against
the exact production snapshot, checked against original CVs and backed up before
any write. No unsupported or conflicting nonblank value should be overwritten.

Original-CV sample: 8 of 8 company proposals and 10 of 10 title proposals were
present in their original files; one title evidence snippet did not match exactly
and remains uncertain. Five of five hybrid education proposals were present in
originals. Ten saved-education institution/degree/year triplets were literally
present in originals, but the existing parser could not independently establish
completion from those layouts. A 25-CV skills sample had 105 of 114 proposed
display skills literally mentioned, compared with 120 of 136 old display skills.
This is a source-mention proxy, not a verified accuracy percentage.

Expected recoverable data fields: at most 17, subject to fresh CV and guard
review; uncertain nonblank company/title profiles: at least 245; most other
profiles lack explicit current-role or completed-education evidence. Estimated
execution after approval and a fresh backup: 30–60 minutes for the guarded small
batch plus readback and service checks. Human review of uncertain records is a
separate, larger task. No claim of four-column correctness for all 2,628 records
is supported by the available evidence.

## Display release result

Release `enter-candidate-accuracy-20261221-r1` activated at 13:12 UTC after a
fresh verified backup, source/build checks, production drift checks, a warm
container acceptance pass across all 2,628 submitted profiles, and a guarded
traffic switch. Live acceptance found 1,950 education institution summaries,
2,608 nonblank skill summaries, 2,508 showing five skills, 2,389 visible company
values and 2,297 visible designation values. Frontend and workers were unchanged;
no migrations, candidate data writes, job publication or emails were performed.
Concurrent candidate submissions during the release were preserved. Private
receipts and rollback evidence are stored at
`/var/lib/enter-candidate-accuracy-20261221-r1/` on the production host.

## Historical correction result

Original private CV files were read for all 17 preliminary blank company/title
proposals. Three title values lacked matching original evidence and were excluded.
The existing guarded dry run rejected three company proposals because the current
Admin supplement disagreed and one title proposal because exact stored text
evidence was missing. The remaining **10 blank designation fields in 10
profiles** passed original-CV and current application guards. They were applied
in one row-locked transaction after the verified 13:01 UTC backup. A full
before/after fingerprint comparison confirmed only those 10 profile fields
changed; no resumes, applications, accounts, memberships, timestamps or other
candidate values changed. No emails were sent. Those titles were already visible
through the evidence-bound Admin fallback, so the visible designation count did
not rise.

Post-correction read-only Admin acceptance still checked all 2,628 submitted
rows: 1,950 education summaries, 2,389 company values, 2,297 designation
values and 2,608 nonblank skill summaries (2,508 showing five). Exact live
drift passed, and all 23 running containers remained up with zero unhealthy.
The seven excluded blank fields and 245 profiles with nonblank company/title CV
disagreements remain for human review; no unsupported values were invented.
