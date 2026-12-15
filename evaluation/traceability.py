"""Score exact predefined claims against a directory of per-case JSON handovers."""
import argparse
import csv
import json
from pathlib import Path


def score(manifest, exports):
    with Path(manifest).open(encoding="utf-8-sig", newline="") as stream:
        targets = list(csv.DictReader(stream))
    keys = set()
    failures = []
    modes = {"matched_excerpt": 0, "explicit_gap": 0}
    for target in targets:
        case = target["case_id"]
        key = (case, target["message_id"], target["claim"])
        if not case.isascii() or not case.isalnum() or not key[2].strip() or key in keys:
            raise ValueError(f"Invalid or duplicate target: {key}")
        keys.add(key)
        mid = int(target["message_id"])
        path = Path(exports) / f"{case}.json"
        reviews = json.loads(path.read_text(encoding="utf-8"))["reviews"] if path.exists() else []
        matches = [r for r in reviews if r.get("message_id") == mid and r.get("claim") == key[2]
                   and r.get("status") in {"supported", "inference", "evidence_needed", "contradicted"}
                   and r.get("message_check") == "matched" and key[2] in r.get("original_answer", "")]
        if any(r.get("source_check") == "matched" and r.get("source_id") and r.get("excerpt", "").strip()
               for r in matches):
            modes["matched_excerpt"] += 1
        elif any(r.get("status") in {"evidence_needed", "inference"} and r.get("evidence_gap", "").strip()
                 for r in matches):
            modes["explicit_gap"] += 1
        else:
            failures.append({"case_id": case, "message_id": mid, "claim": key[2],
                             "reason": "missing export" if not path.exists() else
                             "no matching assessment with intact answer" if not matches else
                             "no current matched excerpt or explicit gap"})
    numerator = sum(modes.values())
    return {"numerator": numerator, "denominator": len(targets),
            "coverage_percent": round(100 * numerator / len(targets), 1) if targets else None,
            "coverage_modes": modes, "failures": failures}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="CSV with case_id,message_id,claim")
    parser.add_argument("exports", type=Path, help="Directory containing CASE.json handovers")
    args = parser.parse_args()
    try:
        print(json.dumps(score(args.manifest, args.exports), indent=2))
    except (OSError, ValueError, KeyError, csv.Error) as error:
        parser.exit(2, f"Traceability input error: {error}\n")