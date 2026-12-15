import csv
import json

import pytest

from evaluation.score_pairs import FIELDS, make_template, summarise


def sheet(tmp_path, rows):
    path = tmp_path / 'scores.csv'
    with path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    (tmp_path / 'S01.json').write_text(json.dumps(dict(case_id='S01', baseline={'answer': 'Original'}, enhanced={'answer': 'New'})), encoding='utf-8')
    return path


def test_template_is_pending_not_failed_and_does_not_overwrite(tmp_path):
    path = tmp_path / 'scores.csv'
    make_template(path)
    result = summarise(path, tmp_path)
    assert result['expected_cases'] == 15
    assert not result['complete_outputs'] and len(result['missing_answers']) == 30
    assert result['arms']['baseline']['metrics']['grounding']['pending'] == 15
    assert result['paired']['core_answer']['assessed_pairs'] == 0
    with pytest.raises(FileExistsError):
        make_template(path)


def test_only_paired_assessed_rows_count_as_improvement(tmp_path):
    rows = [dict(case_id='S01', arm='baseline', core_answer='fail', grounding='pass',
                 citation_accuracy='na', unsupported_claims='1', assessed_claims='3', review_note='One overclaim'),
            dict(case_id='S01', arm='enhanced', core_answer='pass', grounding='fail', review_note='Core fixed, extra overclaim')]
    result = summarise(sheet(tmp_path, rows), tmp_path)
    assert result['paired']['core_answer']['improved'] == 1
    assert result['paired']['grounding']['regressed'] == 1
    assert result['arms']['baseline']['unsupported_rate_percent'] == 33.3
    assert result['arms']['baseline']['metrics']['citation_accuracy']['not_applicable'] == 1
    assert result['arms']['enhanced']['metrics']['core_answer']['assessed'] == 1


@pytest.mark.parametrize('change', [dict(arm='other'), dict(unsupported_claims='2', assessed_claims='1'),
                                     dict(review_note=''), dict(case_id='S02'), dict(core_answer='maybe')])
def test_invalid_scores_rejected(tmp_path, change):
    row = dict(case_id='S01', arm='baseline', core_answer='pass', review_note='Checked')
    with pytest.raises(ValueError):
        summarise(sheet(tmp_path, [dict(row, **change)]), tmp_path)


def test_duplicate_scores_rejected(tmp_path):
    row = dict(case_id='S01', arm='baseline')
    with pytest.raises(ValueError):
        summarise(sheet(tmp_path, [row, row]), tmp_path)