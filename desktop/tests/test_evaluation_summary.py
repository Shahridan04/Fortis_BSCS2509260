"""Aggregation tests use explicit human labels, not model-generated answers."""
import csv
import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "evaluation" / "summarise.py"
spec = importlib.util.spec_from_file_location("evaluation_summary", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def write_reviews(tmp_path, rows):
    path = tmp_path / "reviews.csv"
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(["case_id", *module.METRICS, "review_note"])
        writer.writerows(rows)
    return path


def test_separate_denominators(tmp_path):
    path = write_reviews(tmp_path, [
        ["A", "pass", "fail", "", "Observed contradiction"],
        ["B", "fail", "", "", "Incorrect core answer"],
    ])
    result = module.summarise(path)
    assert result["metrics"]["core_answer"]["pass_rate_percent"] == 50
    assert result["metrics"]["grounding"]["assessed"] == 1
    assert result["metrics"]["grounding"]["pending"] == 1
    assert result["metrics"]["citation_accuracy"]["pass_rate_percent"] is None


@pytest.mark.parametrize("rows", [
    [["A", "maybe", "", "", "Note"]],
    [["A", "pass", "", "", ""]],
    [["", "", "", "", ""]],
    [["A", "", "", "", ""], ["A", "", "", "", ""]],
    [["A", "", ""]],
])
def test_invalid_reviews_rejected(tmp_path, rows):
    with pytest.raises(ValueError):
        module.summarise(write_reviews(tmp_path, rows))


def test_empty_sheet_has_no_rate(tmp_path):
    result = module.summarise(write_reviews(tmp_path, []))
    assert result["cases"] == 0
    assert all(value["pass_rate_percent"] is None for value in result["metrics"].values())


def test_missing_headers_rejected(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("case_id,result\nA,pass\n", encoding="utf-8")
    with pytest.raises(ValueError):
        module.summarise(path)