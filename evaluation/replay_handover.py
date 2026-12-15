"""Replay preserved answers through Fortis without inference, on disposable data."""
import csv
import hashlib
import json
import os
import tempfile
from pathlib import Path


ROOT = Path(__file__).parent


def replay(output):
    from fastapi.testclient import TestClient
    from core import store
    from core.main import app
    from evaluation.traceability import score

    output.mkdir(parents=True, exist_ok=False)
    before = output / "answer-only"
    before.mkdir()
    pack = ROOT / "datasets" / "harbour-soc-case.txt"
    with (ROOT / "handover-targets.csv").open(encoding="utf-8", newline="") as stream:
        targets = list(csv.DictReader(stream))
    with TestClient(app) as client, (output / "manifest.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["case_id", "message_id", "claim"])
        for target in targets:
            case = target["case_id"]
            answer = next(ROOT.glob(f"{case}-*.txt")).read_text(encoding="utf-8").split("ORIGINAL FORTIS ANSWER — ", 1)[1].rstrip("\n")
            eid = store.create_engagement(f"Replay {case}", store._now())["id"]
            mid = store.append_chat_message(eid, "assistant", answer)
            writer.writerow([case, mid, target["claim"]])
            client.post("/upload", files={"file": (pack.name, pack.read_bytes(), "text/plain")},
                        data={"engagement_id": eid}).raise_for_status()
            path = f"/reviews/{eid}"
            context = client.get(path + "/context").raise_for_status().json()
            excerpt = target["source_excerpt"]
            source = next((s for s in context["sources"] if excerpt and excerpt in s["text"]), None)
            if excerpt and source is None:
                raise ValueError(f"{case}: predefined excerpt not found in indexed evidence")
            client.post(path, json=dict(message_id=mid, claim=target["claim"], status=target["status"],
                                        note=target["evidence_gap"], evidence_gap=target["evidence_gap"],
                                        source_id=source["id"] if source else "",
                                        fingerprint=source["fingerprint"] if source else "", excerpt=excerpt)).raise_for_status()
            for fmt in ("json", "md"):
                (output / f"{case}.{fmt}").write_bytes(client.get(path + f"/export/{fmt}").raise_for_status().content)
    return {"dataset_sha256": hashlib.sha256(pack.read_bytes()).hexdigest(),
            "answer_only": score(output / "manifest.csv", before),
            "reviewed": score(output / "manifest.csv", output),
            "limitation": "Scripted analyst inputs on preserved answers; not a model rerun or manual-baseline comparison."}


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory for the synthetic exports")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="fortis-replay-", ignore_cleanup_errors=True) as data:
        for key in ("CHROMA_PERSIST_DIR", "DB_PATH", "UPLOAD_DIR", "REPORT_DIR", "FORTIS_MODELS_DIR"):
            os.environ[key] = str(Path(data) / key)
        os.environ.update(FORTIS_DATA_DIR=data, FORTIS_LLM_BACKEND="stub", EMBEDDING_BACKEND="hash-stub")
        result = replay(args.output)
        (args.output / "results.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, indent=2))