"""Validate and aggregate explicit human scores; never infer scores from prose."""
import argparse
import csv
import json
from pathlib import Path


METRICS = ("core_answer", "grounding", "citation_accuracy")


def summarise(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        required = {"case_id", "review_note", *METRICS}
        if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError("Missing or duplicate CSV headers")
        if not required.issubset(reader.fieldnames):
            raise ValueError("Required columns: " + ", ".join(sorted(required)))
        rows = list(reader)

    seen = set()
    for line, row in enumerate(rows, start=2):
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f"Line {line}: malformed CSV row")
        case_id = row["case_id"].strip()
        if not case_id or case_id in seen:
            raise ValueError(f"Line {line}: empty or duplicate case ID")
        seen.add(case_id)
        for metric in METRICS:
            row[metric] = row[metric].strip().lower()
            if row[metric] not in ("", "pass", "fail"):
                raise ValueError(f"Line {line}: {metric} must be pass, fail or blank")
        if any(row[metric] for metric in METRICS) and not row["review_note"].strip():
            raise ValueError(f"Line {line}: scored cases need a review note")

    results = {}
    for metric in METRICS:
        passed = sum(row[metric] == "pass" for row in rows)
        failed = sum(row[metric] == "fail" for row in rows)
        assessed = passed + failed
        results[metric] = {
            "passed": passed, "failed": failed, "assessed": assessed,
            "pending": len(rows) - assessed,
            "pass_rate_percent": round(100 * passed / assessed, 1) if assessed else None,
        }
    return {"cases": len(rows), "metrics": results,
            "limitations": "Human-reviewed case outcomes, not automated truth checks, "
            "claim-level hallucination rates or before/after improvement. "
            "Pending scores are excluded from each metric's denominator."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", nargs="?", type=Path,
                        default=Path(__file__).with_name("reviews.csv"))
    args = parser.parse_args()
    try:
        result = summarise(args.csv)
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(2, f"Evaluation error: {error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()