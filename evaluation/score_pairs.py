"""Aggregate explicit human reviews of paired prompt outputs; never auto-grade truth."""
import argparse
import csv
import json
from pathlib import Path

from evaluation.compare_prompts import load_cases

METRICS = ('core_answer', 'grounding', 'uncertainty', 'citation_accuracy')
FIELDS = ('case_id', 'arm', *METRICS, 'unsupported_claims', 'assessed_claims', 'review_note')
ARMS = ('baseline', 'enhanced')


def make_template(path):
    with Path(path).open('x', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        for case in load_cases():
            for arm in ARMS:
                writer.writerow(dict(case_id=case['case_id'], arm=arm))


def summarise(scores, outputs):
    expected = {case['case_id'] for case in load_cases()}
    with Path(scores).open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames) or not set(FIELDS).issubset(reader.fieldnames):
            raise ValueError('Missing or duplicate score-sheet headers')
        rows = list(reader)
    indexed = {}
    available = set()
    for case in expected:
        path = Path(outputs) / (case + '.json')
        if path.exists():
            data = json.loads(path.read_text(encoding='utf-8'))
            if data.get('case_id') != case:
                raise ValueError(f'{case}: output case ID mismatch')
            for arm in ARMS:
                answer = data.get(arm, {}).get('answer')
                if isinstance(answer, str) and answer.strip():
                    available.add((case, arm))
    for row in rows:
        if None in row or any(value is None for value in row.values()):
            raise ValueError('Malformed score-sheet row')
        key = (row['case_id'].strip(), row['arm'].strip())
        if key[0] not in expected or key[1] not in ARMS or key in indexed:
            raise ValueError(f'Unknown or duplicate case/arm: {key}')
        for metric in METRICS:
            row[metric] = row[metric].strip().lower()
            if row[metric] not in ('', 'pending', 'pass', 'fail', 'na'):
                raise ValueError(f'{key}: {metric} must be pass/fail/na/pending')
        counts = [row[field].strip() for field in ('unsupported_claims', 'assessed_claims')]
        if bool(counts[0]) != bool(counts[1]):
            raise ValueError(f'{key}: enter both claim counts or neither')
        if counts[0]:
            if not all(count.isascii() and count.isdecimal() for count in counts):
                raise ValueError(f'{key}: claim counts must be non-negative integers')
            bad, total = map(int, counts)
            if bad > total:
                raise ValueError(f'{key}: unsupported claims exceed assessed claims')
            row['counts'] = (bad, total)
        scored = any(row[m] in ('pass', 'fail', 'na') for m in METRICS) or bool(counts[0])
        if scored and (key not in available or not row['review_note'].strip()):
            raise ValueError(f'{key}: scores require a saved nonempty answer and review rationale')
        indexed[key] = row
    results = {}
    for arm in ARMS:
        metrics = {}
        for metric in METRICS:
            values = [indexed.get((case, arm), {}).get(metric, '') for case in expected]
            passed, failed, na = (values.count(value) for value in ('pass', 'fail', 'na'))
            metrics[metric] = dict(passed=passed, failed=failed, assessed=passed + failed,
                                   not_applicable=na, pending=len(expected) - passed - failed - na,
                                   pass_rate_percent=round(100 * passed / (passed + failed), 1) if passed + failed else None)
        counts = [row['counts'] for (case, mode), row in indexed.items() if mode == arm and 'counts' in row]
        bad, total = sum(c[0] for c in counts), sum(c[1] for c in counts)
        results[arm] = dict(metrics=metrics, unsupported_claims=bad, assessed_claims=total,
                            claim_scored_cases=len(counts),
                            unsupported_rate_percent=round(100 * bad / total, 1) if total else None)
    paired = {}
    for metric in METRICS:
        pairs = [(indexed.get((case, 'baseline'), {}).get(metric), indexed.get((case, 'enhanced'), {}).get(metric)) for case in expected]
        valid = [(a, b) for a, b in pairs if a in ('pass', 'fail') and b in ('pass', 'fail')]
        paired[metric] = dict(assessed_pairs=len(valid), improved=valid.count(('fail', 'pass')),
                               regressed=valid.count(('pass', 'fail')), unchanged=sum(a == b for a, b in valid))
    missing = sorted(f'{case}/{arm}' for case in expected for arm in ARMS if (case, arm) not in available)
    return dict(expected_cases=len(expected), available_answers=len(available), missing_answers=missing,
                complete_outputs=not missing, arms=results, paired=paired,
                limitation='Human-scored fixed-evidence prompt comparison, not automatic truth assessment, retrieval quality or statistical proof.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    template = sub.add_parser('template')
    template.add_argument('csv', type=Path)
    summary = sub.add_parser('summary')
    summary.add_argument('csv', type=Path)
    summary.add_argument('outputs', type=Path)
    args = parser.parse_args()
    try:
        if args.command == 'template':
            make_template(args.csv)
        else:
            print(json.dumps(summarise(args.csv, args.outputs), indent=2))
    except (OSError, ValueError, KeyError, csv.Error) as error:
        parser.exit(2, f'Paired evaluation error: {error}\n')