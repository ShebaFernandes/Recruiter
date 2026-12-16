"""Reproducible, offline comparison on manually labelled synthetic evidence."""

import json
import resource
import statistics
import time
from collections import Counter
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from talent.resume_fields import ALIASES, normalise, rules_fields
from talent.services import _parse_resume_text


def canonical(value):
    return normalise(ALIASES.get(normalise(value), value))


def score(cases):
    results = []
    totals = {key: Counter() for key in ["existing_rules", "improved_rules"]}
    latency = {key: [] for key in totals}
    for case in cases:
        start = time.perf_counter()
        rules = _parse_resume_text(
            case["text"], case["id"] + ".txt", [], case.get("layout", {}), []
        )
        latency["existing_rules"].append((time.perf_counter() - start) * 1000)
        start = time.perf_counter()
        new = rules_fields(rules)
        latency["improved_rules"].append((time.perf_counter() - start) * 1000)
        actual = {
            "existing_rules": {
                "headline": rules["headline"],
                "skills": rules["skills"],
                "education": rules["education"],
            },
            "improved_rules": {
                "headline": new["designation"]["value"],
                "skills": [x["value"] for x in new["skills"]],
                "education": [x["degree"] for x in new["education"]],
            },
        }
        row = {
            "id": case["id"],
            "expected": case["expected"],
            "actual": actual,
            "fallback_fields": [
                key for key, q in new["assessments"].items() if q["status"] == "review"
            ],
        }
        results.append(row)
        expected = case["expected"]
        for method, values in actual.items():
            t = totals[method]
            t["resumes"] += 1
            title = normalise(values["headline"])
            gold = normalise(expected["headline"])
            t["designation_correct"] += title == gold
            t["designation_missing"] += bool(gold and not title)
            t["designation_incorrect"] += bool(title and title != gold)
            skills = {canonical(x) for x in values["skills"]}
            gold_skills = {canonical(x) for x in expected["skills"]}
            t["skill_tp"] += len(skills & gold_skills)
            t["skill_fp"] += len(skills - gold_skills)
            t["skill_fn"] += len(gold_skills - skills)
            # A qualification must be present; optional institution text may follow it.
            accepted = [normalise(x) for x in values["education"]]
            gold_education = [normalise(x) for x in expected["education"]]
            matched = sum(any(degree in value for value in accepted) for degree in gold_education)
            extra = sum(not any(degree in value for degree in gold_education) for value in accepted)
            t["education_correct"] += matched == len(gold_education) and extra == 0
            t["education_missing_qualifications"] += len(gold_education) - matched
            t["education_extra_entries"] += extra
            if method == "improved_rules":
                t["fallback_eligible"] += bool(row["fallback_fields"])
    summary = {}
    for method, c in totals.items():

        def fraction(numerator, denominator):
            return round(numerator / denominator, 4) if denominator else None

        summary[method] = {
            **dict(c),
            "designation_accuracy": fraction(c["designation_correct"], c["resumes"]),
            "education_resume_accuracy": fraction(c["education_correct"], c["resumes"]),
            "skills_precision": fraction(c["skill_tp"], c["skill_tp"] + c["skill_fp"]),
            "skills_recall": fraction(c["skill_tp"], c["skill_tp"] + c["skill_fn"]),
            "irrelevant_skill_rate": fraction(c["skill_fp"], c["skill_tp"] + c["skill_fp"]),
            "median_stage_ms": round(statistics.median(latency[method]), 3),
            "max_stage_ms": round(max(latency[method]), 3),
        }
    return {
        "dataset": "manually labelled synthetic v1; not a held-out real-world accuracy claim",
        "summary": summary,
        "cases": results,
        "gemini_requests": 0,
        "peak_process_memory_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        * (1 if __import__("sys").platform == "darwin" else 1024),
    }


class Command(BaseCommand):
    help = "Compare rule extraction offline; no database writes and no Gemini requests."

    def add_arguments(self, parser):
        parser.add_argument("--output")

    def handle(self, *args, **options):
        cases = json.loads(
            (settings.BASE_DIR / "tests/fixtures/hybrid/labelled_resumes.json").read_text()
        )
        report = score(cases)
        if options["output"]:
            Path(options["output"]).write_text(json.dumps(report, indent=2) + "\n")
        self.stdout.write(json.dumps(report["summary"], indent=2))
