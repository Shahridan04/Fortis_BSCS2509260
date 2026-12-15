"""Engagement-scoped, explicitly analyst-linked incident timeline."""
import json
import uuid
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from .. import store
from ..timeline import analyse, utc_timestamp, candidates
from .reviews import require_engagement, sources

router = APIRouter(prefix='/timeline', tags=['incident timeline'])


class EventInput(BaseModel):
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
        events.append(event)
    return analyse(events)


@router.get('/{eid}')
def list_events(eid: str):
    require_engagement(eid)
    return snapshot(eid)


@router.get('/{eid}/context')
def event_context(eid: str):
    require_engagement(eid)
    source_list = sources(eid)
    suggestions, truncated = candidates(source_list)
    return {'sources': source_list, 'candidates': suggestions, 'truncated': truncated,
            'method': 'Literal requested/started/completed lines; inspect negation, action identity and timestamp meaning.'}


def markdown(data):
    def literal(value):
        return '\n'.join('    ' + line for line in str(value).replace('\r', '').split('\n'))
    lines = ['## Incident timeline', '', data['disclaimer'], '']
    for event in data['events']:
        lines += [literal(f"{event['timestamp'] or 'Time unknown'} | {event['action_key']} | {event['phase']}\n"
                          f"Confirmed: {event['confirmed']} | Source check: {event['source_check']}\n"
                          f"Source: {event['filename']} / chunk {event['chunk_index']}\n"
                          f"Source ID: {event['source_id']}\nSHA-256: {event['fingerprint']}\n"
                          f"Timestamp text: {event['timestamp_text']}\nExcerpt: {event['excerpt']}\nNote: {event['note']}"), '']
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
    data = dict(snapshot(eid), engagement_id=eid, schema_version=1)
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
    event.update(id=uuid.uuid4().hex, engagement_id=eid, timestamp=timestamp,
                 action_key=req.action_key.strip().casefold(), created_at=store._now(),
                 filename=source['filename'], chunk_index=source['chunk_index'])
    with store._conn() as conn:
        conn.execute('INSERT INTO timeline_events VALUES (?,?,?)',
                     (event['id'], eid, json.dumps(event, ensure_ascii=True)))
    return event


@router.delete('/{eid}/{event_id}')
def delete_event(eid: str, event_id: str):
    require_engagement(eid)
    with store._conn() as conn:
        deleted = conn.execute('DELETE FROM timeline_events WHERE id=? AND engagement_id=?', (event_id, eid))
        if not deleted.rowcount:
            raise HTTPException(404, 'Event not found')
    return {'deleted': event_id}