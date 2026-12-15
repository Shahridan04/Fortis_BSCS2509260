/* Analyst-reviewed timeline: source content always renders as text, never HTML. */
(() => {
  const dialog = document.createElement('dialog');
  dialog.id = 'dlg-timeline';
  dialog.setAttribute('aria-labelledby', 'tl-title');
  dialog.innerHTML = `
    <div class="er-toolbar"><h3 id="tl-title">Evidence-backed incident timeline</h3><button id="tl-close">Close</button></div>
    <p class="er-help">Suggestions are literal-line heuristics, not facts. Inspect negation and timestamps. Confirm the same action explicitly. A request is never an execution start.</p>
    <p id="tl-status" role="status" aria-live="polite"></p>
    <form id="tl-form">
      <div class="er-grid">
        <section class="er-panel"><h4>1. Inspect evidence</h4>
          <label for="tl-candidate">Candidate suggestion</label><select id="tl-candidate"></select>
          <label for="tl-source">Engagement source</label><select id="tl-source" required></select>
          <pre id="tl-preview" class="er-preview" tabindex="0" aria-label="Timeline source preview"></pre>
          <label for="tl-excerpt">Exact excerpt</label><textarea id="tl-excerpt" required maxlength="16000"></textarea>
        </section>
        <section class="er-panel"><h4>2. Link and assess</h4>
          <label for="tl-action">Action key (same ticket AND operation)</label><input id="tl-action" required maxlength="120" placeholder="IR-SYN-04/session-revocation">
          <label for="tl-phase">Event type</label><select id="tl-phase"><option value="requested">Requested</option><option value="started">Execution started</option><option value="completed">Completion recorded</option><option value="observation">Observation</option></select>
          <label for="tl-time">Exact ISO timestamp from excerpt (blank = unknown)</label><input id="tl-time" maxlength="80" placeholder="2026-12-01T09:10:00Z">
          <label for="tl-note">Assessment / next evidence required</label><textarea id="tl-note" required maxlength="8000"></textarea>
          <label><input id="tl-confirm" type="checkbox"> I reviewed the event type, timestamp meaning and action link</label>
          <div class="row"><button id="tl-save" class="primary">Save event</button></div>
        </section>
      </div>
    </form>
    <section class="er-panel er-saved"><h4>Action checks and execution duration</h4><div id="tl-actions"></div></section>
    <section class="er-panel er-saved"><div class="er-toolbar"><h4>Saved events (UTC; unknown times last)</h4><div class="er-toolbar"><a id="tl-md">Download Markdown</a><a id="tl-json">Download JSON</a></div></div><div id="tl-events"></div></section>`;
  document.body.append(dialog);
  const style = document.createElement('style');
  style.textContent = `#dlg-timeline{width:1040px;max-height:92vh;overflow:auto;padding:clamp(14px,3vw,28px)}
    #dlg-timeline textarea{width:100%;min-height:7rem;resize:vertical;background:var(--bg3);color:var(--text);border:1px solid var(--border);border-radius:6px;padding:10px;font:inherit}
    #dlg-timeline input[type=checkbox]{width:auto}#dlg-timeline :focus-visible{outline:2px solid var(--accent2);outline-offset:2px}
    #tl-events,#tl-actions{display:grid;gap:10px}#dlg-timeline pre{overflow-wrap:anywhere;white-space:pre-wrap;font:inherit}`;
  document.head.append(style);
  const el = id => document.getElementById('tl-' + id);
  let engagement = null;
  let context = null;
  let generation = 0;
  const endpoint = () => '/timeline/' + encodeURIComponent(engagement);
  const showError = error => { el('status').textContent = error.message; };
  el('close').onclick = () => dialog.close();
  dialog.addEventListener('close', () => { generation++; context = null; });

  function selectSource() {
    const source = context.sources.find(s => s.id === el('source').value);
    el('preview').textContent = source ? source.text : '';
    el('excerpt').value = source ? source.text.slice(0, 16000) : '';
    el('time').value = '';
    el('confirm').checked = false;
  }
  el('source').onchange = selectSource;
  el('candidate').onchange = () => {
    if (el('candidate').value === '') return;
    const candidate = context.candidates[Number(el('candidate').value)];
    if (!candidate) return;
    el('source').value = candidate.source_id;
    selectSource();
    el('excerpt').value = candidate.excerpt;
    el('phase').value = candidate.phase;
    el('time').value = candidate.timestamp_text;
  };

  async function refresh(token) {
    const data = await api(endpoint());
    if (token !== generation) return;
    el('actions').replaceChildren();
    for (const action of data.actions) {
      const block = document.createElement('pre');
      block.textContent = `${action.action_key}\nExecution duration: ${action.duration_seconds === null ? 'Not calculable' : action.duration_seconds + ' seconds'}\n${action.warnings.join('\n')}`;
      el('actions').append(block);
      for (const conflict of action.conflicts) {
        const pair = document.createElement('div');
        pair.className = 'er-grid';
        for (const id of conflict.event_ids) {
          const record = data.events.find(item => item.id === id);
          const evidence = document.createElement('pre');
          evidence.className = 'evidence-review needs-check';
          evidence.textContent = `Conflicting ${conflict.phase}: ${record.timestamp}\n${record.filename} / chunk ${record.chunk_index}\n${record.excerpt}`;
          pair.append(evidence);
        }
        el('actions').append(pair);
      }
    }
    if (!data.actions.length) el('actions').textContent = 'No saved action records.';
    el('events').replaceChildren();
    for (const event of data.events) {
      const card = document.createElement('section');
      card.className = event.source_check === 'matched' && event.confirmed ? 'evidence-review' : 'evidence-review needs-check';
      const text = document.createElement('pre');
      text.textContent = `${event.timestamp || 'Time unknown'} · ${event.phase}\nAction: ${event.action_key}\nAnalyst confirmed: ${event.confirmed}\nSource: ${event.filename} / chunk ${event.chunk_index} · ${event.source_check}\nEvidence: ${event.excerpt}\nNote: ${event.note}`;
      const remove = document.createElement('button');
      remove.textContent = 'Delete event';
      remove.onclick = async () => {
        if (!confirm('Delete this event? Sources remain unchanged.')) return;
        const path = endpoint() + '/' + event.id;
        try { await api(path, {method: 'DELETE'}); await refresh(token); } catch (error) { showError(error); }
      };
      card.append(text, remove);
      el('events').append(card);
    }
    if (!data.events.length) el('events').textContent = 'No events saved. Select evidence and record an assessment.';
  }

  window.openIncidentTimeline = async eid => {
    if (!eid) { status('Select an engagement first.', true); return; }
    engagement = eid;
    context = null;
    const token = ++generation;
    el('form').reset();
    for (const id of ['source', 'candidate', 'preview', 'actions', 'events']) el(id).replaceChildren();
    for (const id of ['md', 'json']) el(id).removeAttribute('href');
    el('save').disabled = true;
    el('status').textContent = 'Loading this engagement’s evidence…';
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop = 0;
    try {
      const data = await api(endpoint() + '/context');
      if (token !== generation) return;
      context = data;
      el('source').add(new Option('Select source', ''));
      for (const source of data.sources) el('source').add(new Option(source.filename + ' / chunk ' + source.chunk_index, source.id));
      el('candidate').add(new Option('Manual event entry', ''));
      data.candidates.forEach((candidate, index) => el('candidate').add(new Option(candidate.phase + ' · ' + candidate.excerpt.slice(0, 90), String(index))));
      el('status').textContent = data.truncated ? 'Suggestion scan limited to 100 candidates / 200 KB. Inspect other sources manually.' : data.method;
      el('md').href = endpoint() + '/export/md';
      el('json').href = endpoint() + '/export/json';
      await refresh(token);
      if (token === generation) el('save').disabled = !data.sources.length;
    } catch (error) { if (token === generation) showError(error); }
  };

  el('form').onsubmit = async event => {
    event.preventDefault();
    if (!context || activeId !== engagement) { showError(new Error('Engagement changed; reopen timeline.')); return; }
    const source = context.sources.find(s => s.id === el('source').value);
    if (!source) return;
    const token = generation;
    el('save').disabled = true;
    try {
      await api(endpoint(), {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({
        action_key: el('action').value, phase: el('phase').value, timestamp: el('time').value,
        timestamp_text: el('time').value, source_id: source.id, fingerprint: source.fingerprint,
        excerpt: el('excerpt').value, note: el('note').value, confirmed: el('confirm').checked,
      })});
      if (token !== generation) return;
      await refresh(token);
      el('status').textContent = 'Event saved. Integrity checks do not prove event truth.';
      el('confirm').checked = false;
    } catch (error) { if (token === generation) showError(error); }
    finally { if (token === generation) el('save').disabled = false; }
  };
})();