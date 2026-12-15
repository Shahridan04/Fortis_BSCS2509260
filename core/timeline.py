"""Analyst-linked event ordering; source integrity is not semantic verification."""
from collections import defaultdict
from datetime import datetime, timezone
import re


DISCLAIMER = ('Analyst-linked timeline. A matching excerpt does not prove an event occurred. '
              'Durations use recorded execution starts, never request times.')
ISO_TIME = re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})')


def candidates(source_list):
    """Bounded literal-line suggestions, not NLP extraction or semantic verification."""
    result = []
    scanned = 0
    for source in source_list:
        for line in source['text'].splitlines():
            scanned += len(line)
            if scanned > 200000:
                return result, True
            phases = [phase for phase in ('requested', 'started', 'completed')
                      if re.search(r'\b' + phase + r'\b', line, re.I)]
            times = ISO_TIME.findall(line)
            if not phases:
                continue
            # Multiple verbs/times cannot safely be paired by this simple rule.
            phase = phases[0] if len(phases) == 1 else 'observation'
            timestamp_text = times[0] if len(times) == 1 and len(phases) == 1 else ''
            try:
                timestamp = utc_timestamp(timestamp_text)
            except ValueError:
                timestamp, timestamp_text = None, ''
            result.append(dict(source_id=source['id'], fingerprint=source['fingerprint'],
                               filename=source['filename'], chunk_index=source['chunk_index'],
                               excerpt=line[:16000], phase=phase, timestamp=timestamp,
                               timestamp_text=timestamp_text, confirmed=False))
            if len(result) == 100:
                return result, True
    return result, False


def utc_timestamp(value):
    """Require an explicit timezone; never guess dates or local offsets."""
    if not value:
        return None
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError('Timestamp needs an explicit UTC offset or Z')
    return parsed.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')


def analyse(events):
    groups = defaultdict(list)
    for event in events:
        groups[event['action_key']].append(event)
    actions = []
    for key, records in sorted(groups.items()):
        current = [r for r in records if r['confirmed'] and r['source_check'] == 'matched']
        conflicts = []
        for phase in ('requested', 'started', 'completed'):
            dated = [r for r in current if r['phase'] == phase and r['timestamp']]
            if len({r['timestamp'] for r in dated}) > 1:
                conflicts.append({'phase': phase, 'event_ids': [r['id'] for r in dated]})
        warnings = []
        if len(current) != len(records):
            warnings.append('Unconfirmed or changed/missing evidence requires reassessment.')
        if conflicts:
            warnings.append('Conflicting timestamps: inspect both sources; no record was selected.')
        starts = {r['timestamp'] for r in current if r['phase'] == 'started' and r['timestamp']}
        ends = {r['timestamp'] for r in current if r['phase'] == 'completed' and r['timestamp']}
        unknown = any(r['phase'] in ('started', 'completed') and not r['timestamp'] for r in current)
        duration = None
        if len(starts) == len(ends) == 1 and not warnings and not unknown:
            seconds = (datetime.fromisoformat(next(iter(ends)).replace('Z', '+00:00')) -
                       datetime.fromisoformat(next(iter(starts)).replace('Z', '+00:00'))).total_seconds()
            if seconds >= 0:
                duration = seconds
            else:
                warnings.append('Completion precedes execution start.')
        elif unknown:
            warnings.append('An execution timestamp is unknown.')
        if not ends:
            warnings.append('Completion time unconfirmed; obtain a completion record.')
        if not starts:
            warnings.append('Execution start unconfirmed; request time cannot substitute.')
        actions.append({'action_key': key, 'conflicts': conflicts, 'warnings': warnings,
                        'duration_seconds': duration,
                        'completion_recorded': bool(ends)})
    ordered = sorted(events, key=lambda r: (r['timestamp'] is None,
                     datetime.fromisoformat(r['timestamp'].replace('Z', '+00:00')) if r['timestamp']
                     else datetime.max.replace(tzinfo=timezone.utc), r['id']))
    return {'events': ordered, 'actions': actions, 'disclaimer': DISCLAIMER}