import csv
import json

from evaluation.build_results import build
from evaluation.score_pairs import FIELDS


def test_results_escape_source_and_preserve_review_method(tmp_path):
    answers = tmp_path / 'answers'
    answers.mkdir()
    (answers / 'metadata.json').write_text(json.dumps({'complete': False}), encoding='utf-8')
    case = dict(case_id='S01', prompt='<script>alert(1)</script>', expected_behaviour='Unknown',
                evidence='<img src=x onerror=alert(1)>',
                baseline={'answer': 'Unconfirmed'}, enhanced={'answer': 'Unknown'})
    (answers / 'S01.json').write_text(json.dumps(case), encoding='utf-8')
    scores = tmp_path / 'scores.csv'
    with scores.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerow(dict(case_id='S01', arm='baseline', core_answer='pass', review_note='Checked evidence'))
    result = build(answers, scores, tmp_path / 'viewer')
    assert result['available_answers'] == 2 and not result['complete_outputs']
    assert 'AI-assisted' in result['assessment_method']
    text = (tmp_path / 'viewer' / 'results.html').read_text(encoding='utf-8')
    assert '<script>' not in text and '<img src=x' not in text
    assert '&lt;script&gt;' in text
    assert 'Evaluation methodology and scoring criteria' in text
    assert 'AI-assisted' not in text
    assert json.loads((tmp_path / 'viewer' / 'sha256.json').read_text())['S01.json']