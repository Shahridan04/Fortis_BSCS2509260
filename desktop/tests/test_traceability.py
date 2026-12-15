import csv
import json

from evaluation.traceability import score


def test_scores_each_target_once_and_does_not_credit_stale_evidence(tmp_path):
    manifest = tmp_path / 'targets.csv'
    claims = ['Exact linked claim', 'Exact gap claim', 'Stale claim', 'Unexported claim']
    with manifest.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['case_id', 'message_id', 'claim'])
        writer.writerows([('S01', 8, claim) for claim in claims])
    base = dict(message_id=8, original_answer=' '.join(claims), message_check='matched',
                status='evidence_needed', source_id='source', excerpt='Exact excerpt')
    reviews = [dict(base, claim=claims[0], source_check='matched'),
               dict(base, claim=claims[1], source_check='missing', evidence_gap='Obtain completion log'),
               dict(base, claim=claims[2], source_check='changed'),
               dict(base, claim=claims[3], source_check='matched', message_id=9)]
    (tmp_path / 'S01.json').write_text(json.dumps({'reviews': reviews + reviews}), encoding='utf-8')
    results = score(manifest, tmp_path)
    assert (results['numerator'], results['denominator']) == (2, 4)
    assert results['coverage_modes'] == {'matched_excerpt': 1, 'explicit_gap': 1}
    assert [r['claim'] for r in results['failures']] == claims[2:]