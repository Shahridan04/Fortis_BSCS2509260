/* Analyst-reviewed timeline: source content always renders as text, never HTML. */
(() => {
  const dialog = document.createElement('dialog');
  dialog.id = 'dlg-timeline';
  dialog.setAttribute('aria-labelledby', 'tl-title');
  dialog.innerHTML = `
    <div class="er-toolbar"><h3 id="tl-title">Evidence-backed incident timeline</h3><button id="tl-close">Close</button></div>
    <p class="er-help">Suggestions are literal-line heuristics, not facts. Inspect negation and timestamps. Confirm the same action explicitly. A request is never an execution start.</p>
    <p id="tl-status" role="status" aria-live="polite"></p>
    <section class="er-panel" id="tl-summary"></section>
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
          <div id="tl-tags"></div>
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
  style.textContent += `
    #dlg-timeline .tl-row{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin:10px 0}
    #dlg-timeline .tl-row>*{flex:1 1 145px;min-width:0}
    #dlg-timeline .tl-box{border:1px solid var(--border);border-radius:8px;padding:10px;background:var(--bg3);overflow-wrap:anywhere}
    #dlg-timeline .tl-box strong{display:block;font-size:1.4em;color:var(--accent2)}
    #dlg-timeline .tl-box textarea{min-height:4em}
    #dlg-timeline .tl-tag{cursor:pointer;color:var(--accent2);border:1px solid currentColor;border-radius:12px;padding:5px 10px;width:fit-content;overflow-wrap:anywhere}
    #dlg-timeline .tl-alert{color:var(--warning,#d99532)}
    #dlg-timeline details{margin:8px 0;min-width:0}
    #dlg-timeline progress{accent-color:var(--accent2)}
    #dlg-timeline select,#dlg-timeline input{max-width:100%}
    #dlg-timeline [hidden]{display:none!important}
    #dlg-timeline{max-width:calc(100vw - 16px);box-sizing:border-box;overflow-wrap:anywhere}
    #dlg-timeline :is(input:not([type=checkbox]),select,textarea){display:block;width:100%;min-width:0;box-sizing:border-box;margin:5px 0 10px;padding:9px;border:1px solid var(--border);border-radius:6px;background:var(--bg3);color:var(--text)}
    #dlg-timeline :is(h4,p){margin:8px 0}
    #dlg-timeline .tl-box{margin:6px 0}
    #dlg-timeline :is(.tl-box strong,a,.tl-tag:not(.tl-alert)){color:#96c9ff}
    #dlg-timeline .tl-alert{color:#ffca80}
    #dlg-timeline :is(button,summary){white-space:normal;max-width:100%;margin:3px 5px 3px 0}
    #dlg-timeline .tl-assist{border-left:3px solid var(--accent);padding-left:12px;margin:8px 0}
    #dlg-timeline .tl-assist pre{max-height:9em;overflow:auto}
    #dlg-timeline #tl-tags{padding:6px 0;margin:12px 0;border-block:1px solid var(--border)}
    #tl-summary{margin-bottom:14px}
    @media(max-width:540px){#dlg-timeline .tl-row>*{flex-basis:100%}#tl-summary .tl-row .tl-box{flex:1 1 40%;margin:0}}`;
  document.head.append(style);
  const el = id => document.getElementById('tl-' + id);
  let engagement = null;
  let context = null;
  let generation = 0;
  let editor;
  const states = {reviewed:'Reviewed', pending:'Pending review', changed:'Review required — source changed', missing:'Evidence missing'};
  function node(type, text = '', cls = '') {
    const item = document.createElement(type);
    item.textContent = text;
    item.className = cls;
    return item;
  }
  function button(label, click) {
    const control = node('button', label);
    control.type = 'button';
    control.onclick = click;
    return control;
  }
  const title = id => `${id} · ${context.techniques[id]?.title || 'Unavailable technique'}`;
  const methods = {manual:'Manual', semantic:'Local AI match', catalogue:'Catalogue title match'};
  function tagEditor(root, tags = [], saved = null) {
    const search = node('input'), picker = node('select'), rows = node('div');
    const fields = new Map();
    search.type = 'search';
    search.placeholder = 'Search by technique ID or name';
    search.setAttribute('aria-label', search.placeholder);
    picker.setAttribute('aria-label', 'Add ATT&CK technique');
    function options() {
      const ids = Object.keys(context.techniques).filter(id => !fields.has(id) && title(id).toLowerCase().includes(search.value.trim().toLowerCase()));
      picker.replaceChildren(new Option(ids.length ? 'Add technique…' : 'No matching techniques', ''));
      ids.forEach(id => picker.add(new Option(title(id), id)));
    }
    function add({id, justification = '', reviewed = false, method = 'manual'}) {
      const box = node('div', '', 'tl-box');
      const reason = node('textarea'), check = node('input');
      reason.required = true;
      reason.maxLength = 2000;
      reason.value = justification;
      reason.placeholder = 'Which part of this excerpt supports the tag?';
      reason.setAttribute('aria-label', `Justification for ${id}`);
      check.type = 'checkbox';
      check.checked = reviewed;
      reason.oninput = () => { check.checked = false; reason.setCustomValidity(reason.value.trim() ? '' : 'Enter a justification'); };
      const label = node('label');
      label.append(check, ' I reviewed this classification against the excerpt');
      box.append(node('b', title(id)), node('div', `${context.techniques[id]?.tactic} · ${methods[method]}`, 'er-help'), reason, label,
        button(`Remove ${id}`, () => { fields.delete(id); box.remove(); options(); search.focus(); }));
      fields.set(id, {reason, check, method});
      rows.append(box);
    }
    const results = node('div', '', 'tl-assist');
    results.setAttribute('aria-live', 'polite');
    const token = generation;
    let revision = 0;
    const suggest = button('Suggest from excerpt', async () => {
      const source = saved || context.sources.find(s => s.id === el('source').value);
      const excerpt = saved ? saved.excerpt : el('excerpt').value;
      if (!source || !excerpt.trim()) { results.textContent = 'Select a source and an exact excerpt first.'; return; }
      const request = ++revision;
      suggest.disabled = true;
      results.textContent = 'Checking local catalogue…';
      try {
        const data = await api(endpoint() + '/suggest', {method:'POST', headers:{'Content-Type':'application/json'},
          body:JSON.stringify({source_id:saved ? saved.source_id : source.id, fingerprint:source.fingerprint, excerpt})});
        if (token !== generation || revision !== request || !results.isConnected) return;
        results.replaceChildren(node('p', data.message, 'er-help'));
        const choices = data.suggestions.filter(s => !fields.has(s.id));
        if (!choices.length) results.append(node('p', 'No new matches. You can still tag manually.'));
        for (const item of choices) {
          const box = node('div', '', 'tl-box');
          box.append(node('b', title(item.id)), node('p', methods[item.method] + ' · Not reviewed', 'er-help'),
            node('pre', item.evidence), node('p', context.techniques[item.id].text, 'er-help'),
            button('Accept as draft', () => {
              if (!fields.has(item.id)) add(item);
              box.remove(); options(); fields.get(item.id).reason.focus();
            }), button('Reject', () => { box.remove(); suggest.focus(); }));
          results.append(box);
        }
      } catch (err) {
        if (request === revision) results.textContent = err.message + ' Manual tagging remains available.';
      } finally { if (request === revision) suggest.disabled = false; }
    });
    root.replaceChildren(node('h4', 'MITRE ATT&CK · Optional'), suggest,
      node('p', 'Matches are leads, not findings. Check the excerpt and justify each tag before saving.', 'er-help'), results, search, picker, rows);
    tags.forEach(add);
    options();
    search.oninput = options;
    search.onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); picker.focus(); } };
    picker.onchange = () => {
      const id = picker.value;
      if (!id) return;
      add({id}); search.value = ''; options(); fields.get(id).reason.focus();
    };
    return {
      read: () => Array.from(fields, ([id, f]) => ({id, method:f.method, justification:f.reason.value, reviewed:f.check.checked})),
      unreview: () => {
        revision++; results.replaceChildren(); suggest.disabled = false;
        fields.forEach(f => { f.check.checked = false; });
      }
    };
  }
  el('excerpt').oninput = () => editor?.unreview();
  const endpoint = () => '/timeline/' + encodeURIComponent(engagement);
  const showError = error => { el('status').textContent = error.message; };
  el('close').onclick = () => dialog.close();
  dialog.addEventListener('close', () => { generation++; context = null; });

  function selectSource() {
    editor = tagEditor(el('tags'));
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

  function showTags(card, event, token) {
    const tags = event.tags || [];
    if (!tags.length) card.append(node('p', 'ATT&CK: Not assigned'));
    for (const tag of tags) {
      const technique = context.techniques[tag.id];
      const details = node('details');
      const badge = node('summary', `${title(tag.id)} · ${technique?.tactic || 'Unknown'} · ${states[tag.status]}`,
        tag.status === 'reviewed' ? 'tl-tag' : 'tl-tag tl-alert');
      details.append(badge, node('p', methods[tag.method] || 'Manual', 'er-help'), node('p', technique?.text), node('pre', 'Justification: ' + tag.justification));
      if (technique) {
        const link = node('a', 'MITRE reference ↗');
        link.href = `https://attack.mitre.org/techniques/${encodeURIComponent(tag.id)}/`;
        link.target = '_blank'; link.rel = 'noopener noreferrer';
        details.append(link);
      }
      card.append(details);
    }
    if (event.source_check !== 'matched') {
      card.append(node('p', 'Tag editing unavailable: ' + states[event.source_check], 'tl-alert'));
      return;
    }
    const edit = button(tags.length ? 'Edit tags' : 'Add tags', () => {
      edit.hidden = true;
      const form = node('form'), fields = node('div'), error = node('p');
      error.setAttribute('role', 'alert');
      const draft = tagEditor(fields, tags, event);
      const save = node('button', 'Save tags', 'primary');
      form.append(fields, error, save, button('Cancel', () => { form.remove(); edit.hidden = false; edit.focus(); }));
      edit.after(form);
      fields.querySelector('input').focus();
      form.onsubmit = async e => {
        e.preventDefault();
        if (activeId !== engagement || token !== generation) { error.textContent = 'Reopen timeline.'; return; }
        save.disabled = true;
        try {
          await api(`${endpoint()}/${event.id}/tags`, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({tags:draft.read()})});
          if (token === generation) await refresh(token);
        } catch (err) { error.textContent = err.message; save.disabled = false; }
      };
    });
    card.append(edit);
  }

  function summary(events) {
    const panel = el('summary'), metrics = node('div', '', 'tl-row');
    panel.replaceChildren(node('h4', 'MITRE ATT&CK · Incident overview'), metrics);
    const tags = events.flatMap(e => e.tags || []);
    const ids = new Set(tags.map(t => t.id));
    const tactic = tag => context.techniques[tag.id]?.tactic;
    const counts = new Map();
    for (const event of events) {
      for (const name of new Set((event.tags || []).map(tactic).filter(Boolean))) {
        counts.set(name, (counts.get(name) || 0) + 1);
      }
    }
    const tagged = events.filter(e => e.tags?.length).length;
    for (const [label, value] of [['Events', events.length], ['Tagged events', tagged], ['Techniques', ids.size],
      ['Tactics', counts.size], ['Tags needing review', tags.filter(t => t.status !== 'reviewed').length]]) {
      const cell = node('div', label, 'tl-box');
      cell.prepend(node('strong', value)); metrics.append(cell);
    }
    panel.append(node('p', tagged ? 'Events per tactic · All tags, including unreviewed. One local catalogue grouping per technique.' : 'No techniques assigned yet.', 'er-help'));
    for (const [name, count] of counts) {
      const row = node('div', '', 'tl-row'), bar = node('progress');
      bar.max = tagged; bar.value = count; bar.setAttribute('aria-label', name);
      row.append(node('span', `${name} · ${count}`), bar); panel.append(row);
    }
    const filters = node('div', '', 'tl-row'), result = node('p');
    result.setAttribute('role', 'status');
    panel.append(filters, result);
    function filter(label, choices) {
      const select = node('select');
      select.setAttribute('aria-label', label);
      select.add(new Option(label, ''));
      for (const [value, text] of choices) select.add(new Option(text, value));
      filters.append(select);
      return select;
    }
    const group = filter('All tactics', Array.from(counts.keys(), name => [name,name]));
    const technique = filter('All techniques', Array.from(ids, id => [id,title(id)]));
    const status = filter('All review states', Object.entries({tagged:'Tagged', none:'Unassigned', ...states}));
    function apply() {
      let shown = 0;
      const cards = el('events').children;
      events.forEach((event, index) => {
        const tags = event.tags || [];
        const match = !tags.length ? !group.value && !technique.value && ['', 'none'].includes(status.value) :
          tags.some(tag => (!group.value || group.value === tactic(tag)) && (!technique.value || technique.value === tag.id) &&
            ['', 'tagged', tag.status].includes(status.value));
        cards[index].hidden = !match;
        if (match) shown++;
      });
      result.textContent = `Showing ${shown} of ${events.length} saved events · Totals and action checks remain unfiltered`;
    }
    filters.onchange = apply;
    const jump = node('a', 'View saved events ↓');
    jump.href = '#tl-events';
    jump.onclick = e => { e.preventDefault(); el('events').scrollIntoView(); };
    panel.append(jump);
  }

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
    summary(data.events);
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
      card.append(text);
      showTags(card, event, token);
      card.append(remove);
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
    editor = null;
    for (const id of ['source', 'candidate', 'preview', 'actions', 'events', 'summary', 'tags']) el(id).replaceChildren();
    for (const id of ['md', 'json']) el(id).removeAttribute('href');
    el('save').disabled = true;
    el('status').textContent = 'Loading this engagement’s evidence…';
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop = 0;
    try {
      const data = await api(endpoint() + '/context');
      if (token !== generation) return;
      context = data;
      editor = tagEditor(el('tags'));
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
        tags: editor.read(), action_key: el('action').value, phase: el('phase').value, timestamp: el('time').value,
        timestamp_text: el('time').value, source_id: source.id, fingerprint: source.fingerprint,
        excerpt: el('excerpt').value, note: el('note').value, confirmed: el('confirm').checked,
      })});
      if (token !== generation) return;
      await refresh(token);
      if (token !== generation) return;
      editor = tagEditor(el('tags'));
      el('status').textContent = 'Event saved. Integrity checks do not prove event truth.';
      el('confirm').checked = false;
    } catch (error) { if (token === generation) showError(error); }
    finally { if (token === generation) el('save').disabled = false; }
  };
})();