"""Privacy-safe preservation comparison. Never overwrites legitimate live edits.

Inputs are server-side field fingerprints and upload metadata, not resume contents.
A new upload may legitimately update its existing candidate. Unknown deltas require
review; they are never hidden or 'fixed' by restoring old candidate values.
"""

from job_alert_replacement import require


def compare(before, after, *, fresh_resume_owners):
    report = {
        "unchanged_tables": [],
        "concurrent_new_upload_profiles": [],
        "unexplained_profile_changes": [],
        "deleted_profiles": [],
    }
    for table in ["career_applications", "historical_resumes"]:
        original = dict(before[table])
        current = dict(after[table])
        require(
            all(current.get(pk) == pin for pk, pin in original.items()),
            "historical_data_delta_requires_review:" + table,
        )
        report["unchanged_tables"].append(table)
    original, current = dict(before["candidate_profiles"]), dict(after["candidate_profiles"])
    allowed = {
        row["candidate_id"]
        for row in fresh_resume_owners
        if (
            row["resume_id"] > before["max_resume_id"]
            and row["uploaded_at"] >= before["recorded_at"]
        )
        or row["resume_id"] in before.get("pending_resume_ids", [])
    }
    for pk, pin in original.items():
        if pk not in current:
            report["deleted_profiles"].append(pk)
        elif current[pk] != pin:
            report[
                "concurrent_new_upload_profiles" if pk in allowed else "unexplained_profile_changes"
            ].append(pk)
    report["requires_review"] = bool(
        report["unexplained_profile_changes"] or report["deleted_profiles"]
    )
    return report
