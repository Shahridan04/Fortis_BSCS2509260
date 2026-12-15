"""Execute predefined deterministic timeline rules; not a model-quality benchmark."""
import hashlib
import json
from pathlib import Path

from core.timeline import analyse, utc_timestamp


def evaluate(path=None):
    path = Path(path) if path else Path(__file__).with_name('timeline_cases.json')
    raw = path.read_bytes()
    cases = json.loads(raw)['cases']
    results = []
    for case in cases:
        events = [dict(id=str(i), action_key='same-analyst-linked-action', phase=phase,
                       timestamp=utc_timestamp(time), confirmed=True, source_check='matched')
                  for i, (phase, time) in enumerate(case['records'])]
        action = analyse(events)['actions'][0]
        passed = action['duration_seconds'] == case['duration_seconds'] and len(action['conflicts']) == case['conflicts']
        results.append(dict(case_id=case['id'], passed=passed,
                            expected_duration=case['duration_seconds'], actual_duration=action['duration_seconds'],
                            expected_conflicts=case['conflicts'], actual_conflicts=len(action['conflicts'])))
    return dict(dataset_sha256=hashlib.sha256(raw).hexdigest(), passed=sum(r['passed'] for r in results),
                total=len(results), results=results,
                limitation='Predefined synthetic rule fixtures with analyst links supplied. Not event-extraction accuracy, unseen-model performance or a human-user study.')


if __name__ == '__main__':
    result = evaluate()
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result['passed'] == result['total'] else 1)