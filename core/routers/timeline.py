"""Engagement-scoped, explicitly analyst-linked incident timeline."""
import json
import uuid
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from .. import store
from ..timeline import analyse, utc_timestamp, candidates
from ..timeline_suggestions import suggest
from .reviews import require_engagement, sources

router = APIRouter(prefix='/timeline', tags=['incident timeline'])


def catalogue():
    path = Path(__file__).parents[1] / 'frameworks' / 'mitre_attack.json'
    # The bundled subset groups techniques under one local tactic heading.
    result = {}
    for entry in json.loads(path.read_text(encoding='utf-8')):
        if entry['id'].startswith('TA'):
            tactic = entry['title']
        else:
            result[entry['id']] = dict(entry, tactic=tactic)
    return result


TECHNIQUES = catalogue()


class Tag(BaseModel):
    id: str
    method: Literal['manual', 'semantic', 'catalogue'] = 'manual'
    justification: str = Field(max_length=2000)
    reviewed: bool = False


class TagInput(BaseModel):
    tags: list[Tag] = Field(default_factory=list, max_length=len(TECHNIQUES))

    def validated_tags(self):
        seen = set()
        result = []
        for tag in self.tags:
            if tag.id not in TECHNIQUES or tag.id in seen or not tag.justification.strip():
                raise HTTPException(400, 'Select distinct catalogue techniques and justify each tag')
            seen.add(tag.id)
            result.append(dict(tag.model_dump(), justification=tag.justification.strip()))
        return result


class EventInput(TagInput):
    action_key: str = Field(min_length=1, max_length=120)
    phase: Literal['requested', 'started', 'completed', 'observation']
    timestamp: str = Field(default='', max_length=80)
    source_id: str = Field(min_length=1, max_length=500)
    fingerprint: str = Field(min_length=64, max_length=64)
    excerpt: str = Field(min_length=1, max_length=16000)
    timestamp_text: str = Field(default='', max_length=80)
    note: str = Field(min_length=1, max_length=8000)
    confirmed: bool = False


def snapshot(eid):
    current = {s['id']: s for s in sources(eid)}
    with store._conn() as conn:
        rows = conn.execute('SELECT payload FROM timeline_events WHERE engagement_id=?', (eid,)).fetchall()
    events = []
    for row in rows:
        event = json.loads(row['payload'])
        source = current.get(event['source_id'])
        event['source_check'] = ('missing' if source is None else
                                 'matched' if event['fingerprint'] == source['fingerprint'] else 'changed')
        for tag in event.get('tags', []):
            tag['status'] = (event['source_check'] if event['source_check'] != 'matched'
                             else 'reviewed' if tag['reviewed'] else 'pending')
            entry = TECHNIQUES.get(tag['id'], {})
            tag.setdefault('method', 'manual')
            tag.update(technique=entry.get('title'), tactic=entry.get('tactic'),
                       catalogue_version=entry.get('version'), reference=entry.get('source_url'))
        events.append(event)
    data = analyse(events)
    tags = [tag for event in events for tag in event.get('tags', [])]
    data['attack_summary'] = {
        'events': len(events), 'tagged_events': sum(bool(e.get('tags')) for e in events),
        'techniques': sorted({t['id'] for t in tags}),
        'tactics': sorted({t['tactic'] for t in tags if t['tactic']}),
        'reviewed': sum(t['status'] == 'reviewed' for t in tags),
        'needs_review': sum(t['status'] != 'reviewed' for t in tags),
        'scope': 'All saved tags; one local tactic grouping per technique. Tags do not establish compromise.'}
    return data


@router.get('/{eid}')
def list_events(eid: str):
    require_engagement(eid)
    return snapshot(eid)


@router.get('/{eid}/context')
def event_context(eid: str):
    require_engagement(eid)
    source_list = sources(eid)
    suggestions, truncated = candidates(source_list)
    return {'techniques': TECHNIQUES, 'sources': source_list, 'candidates': suggestions, 'truncated': truncated,
            'method': 'Literal requested/started/completed lines; inspect negation, action identity and timestamp meaning.'}


class SuggestionInput(BaseModel):
    source_id: str = Field(min_length=1, max_length=500)
    fingerprint: str = Field(min_length=64, max_length=64)
    excerpt: str = Field(min_length=1, max_length=16000)


@router.post('/{eid}/suggest')
def suggest_tags(eid: str, req: SuggestionInput):
    require_engagement(eid)
    source = next((s for s in sources(eid) if s['id'] == req.source_id), None)
    if not source or source['fingerprint'] != req.fingerprint:
        raise HTTPException(409, 'Source missing or changed; reopen timeline')
    if not req.excerpt.strip() or req.excerpt not in source['text']:
        raise HTTPException(400, 'Select an exact source excerpt')
    return suggest(req.excerpt, TECHNIQUES)


def markdown(data):
    def literal(value):
        return '\n'.join('    ' + line for line in str(value).replace('\r', '').split('\n'))
    lines = ['## Incident timeline', '', data['disclaimer'], '']
    summary = data['attack_summary']
    lines += ['### MITRE ATT&CK summary', '', summary['scope'], '',
              f"Tagged events: {summary['tagged_events']} / {summary['events']}  ",
              f"Techniques: {', '.join(summary['techniques']) or 'None'}  ",
              f"Tactics: {', '.join(summary['tactics']) or 'None'}  ",
              f"Reviewed tags: {summary['reviewed']} | Needs review: {summary['needs_review']}", '',
              '### Timeline events', '']
    for event in data['events']:
        lines += [literal(f"{event['timestamp'] or 'Time unknown'} | {event['action_key']} | {event['phase']}\n"
                          f"Confirmed: {event['confirmed']} | Source check: {event['source_check']}\n"
                          f"Source: {event['filename']} / chunk {event['chunk_index']}\n"
                          f"Source ID: {event['source_id']}\nSHA-256: {event['fingerprint']}\n"
                          f"Timestamp text: {event['timestamp_text']}\nExcerpt: {event['excerpt']}\nNote: {event['note']}"), '']
        for tag in event.get('tags', []):
            lines += [literal(f"{tag['id']} · {tag['technique']} | {tag['tactic']} | {tag['catalogue_version']}\n"
                              f"Method: {tag['method']} | Review status: {tag['status']}\n"
                              f"Justification: {tag['justification']}\nReference: {tag['reference']}"), '']
    for action in data['actions']:
        duration = action['duration_seconds']
        lines += [literal(f"Action: {action['action_key']}\nExecution duration (seconds): "
                          f"{duration if duration is not None else 'Not calculable'}\n"
                          + '\n'.join(action['warnings'])), '']
    return '\n'.join(lines)


@router.get('/{eid}/export/{fmt}')
def export_timeline(eid: str, fmt: str):
    require_engagement(eid)
    if fmt not in ('json', 'md'):
        raise HTTPException(400, 'Export format must be json or md')
    data = dict(snapshot(eid), engagement_id=eid, schema_version=2)
    return Response(json.dumps(data, indent=2) if fmt == 'json' else markdown(data),
                    media_type='application/json' if fmt == 'json' else 'text/markdown',
                    headers={'Content-Disposition': f'attachment; filename="incident-timeline.{fmt}"'})


@router.post('/{eid}')
def save_event(eid: str, req: EventInput):
    require_engagement(eid)
    if not req.action_key.strip() or not req.note.strip() or not req.excerpt.strip():
        raise HTTPException(400, 'Action, note and excerpt must not be blank')
    source = next((s for s in sources(eid) if s['id'] == req.source_id), None)
    if source is None:
        raise HTTPException(400, 'Source missing or outside this engagement')
    if req.fingerprint != source['fingerprint']:
        raise HTTPException(409, 'Source changed; reload context')
    if req.excerpt not in source['text']:
        raise HTTPException(400, 'Evidence must be an exact source excerpt')
    try:
        timestamp = utc_timestamp(req.timestamp)
        if timestamp and (not req.timestamp_text.strip() or req.timestamp_text not in req.excerpt or
                          utc_timestamp(req.timestamp_text) != timestamp):
            raise ValueError('Timestamp must match an explicit ISO timestamp in the excerpt')
        if not timestamp and req.timestamp_text:
            raise ValueError('Clear timestamp text when time is unknown')
    except (ValueError, OverflowError) as error:
        raise HTTPException(400, str(error)) from error
    event = req.model_dump()
    event['tags'] = req.validated_tags()
    event.update(id=uuid.uuid4().hex, engagement_id=eid, timestamp=timestamp,
                 action_key=req.action_key.strip().casefold(), created_at=store._now(),
                 filename=source['filename'], chunk_index=source['chunk_index'])
    with store._conn() as conn:
        conn.execute('INSERT INTO timeline_events VALUES (?,?,?)',
                     (event['id'], eid, json.dumps(event, ensure_ascii=True)))
    return event


@router.post('/{eid}/{event_id}/tags')
def update_tags(eid: str, event_id: str, req: TagInput):
    require_engagement(eid)
    tags = req.validated_tags()
    with store._conn() as conn:
        row = conn.execute('SELECT payload FROM timeline_events WHERE engagement_id=? AND id=?',
                           (eid, event_id)).fetchone()
        if not row:
            raise HTTPException(404, 'Event not found')
        event = json.loads(row['payload'])
        source = next((s for s in sources(eid) if s['id'] == event['source_id']), None)
        if not source or source['fingerprint'] != event['fingerprint'] or event['excerpt'] not in source['text']:
            raise HTTPException(409, 'Evidence missing or changed; reopen timeline and inspect source')
        event['tags'] = tags
        updated = conn.execute('UPDATE timeline_events SET payload=? WHERE engagement_id=? AND id=? AND payload=?',
                               (json.dumps(event), eid, event_id, row['payload']))
        if not updated.rowcount:
            raise HTTPException(409, 'Event changed; reopen timeline')
    return event


@router.delete('/{eid}/{event_id}')
def delete_event(eid: str, event_id: str):
    require_engagement(eid)
    with store._conn() as conn:
        deleted = conn.execute('DELETE FROM timeline_events WHERE id=? AND engagement_id=?', (event_id, eid))
        if not deleted.rowcount:
            raise HTTPException(404, 'Event not found')
    return {'deleted': event_id}