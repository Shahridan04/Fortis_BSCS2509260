# Evidence-backed incident timeline

## Purpose and limits

The timeline records analyst-linked events, not automatically verified incident
facts. Literal-line suggestions use only `requested`, `started`, `completed` and
explicit ISO timestamps with offsets. They can include negation, unrelated
actions, policy examples or overlapping chunks. They deliberately do not infer
ticket identity, successful containment, ambiguous dates or semantic truth.
Every suggested field must be reviewed. Dates without a time and offset stay
unknown. Manual source entry remains available for unsupported wording.

An action key must identify the same ticket **and operation**, not just the same
incident. Only analyst-confirmed records whose indexed source fingerprints still
match can contribute to an execution duration. One distinct execution start and
one completion, with nonnegative ordering and no conflicting, undated or stale
records in that action, are required. Requested times never substitute for starts.
Multiple legitimate attempts should use distinct action keys; otherwise the
conservative rule may label them as conflicting. Source fingerprints detect
indexed content changes; they do not authenticate the originating document.

Correct a saved event by deleting it and saving the corrected assessment. This
version is persistent but is not an immutable edit/deletion audit ledger.

## Screenshot walkthrough (desktop)

Use a disposable engagement. Restart Fortis to load the new code; retain your
normal real-model configuration. Record the actual commit and configuration.
Do not mix these fictional demonstration records with historical Harbour scores.

1. **Unknown completion:** upload `datasets/harbour-soc-case.txt`. Open
   **Incident timeline** and choose the suggestion beginning `Ticket IR-SYN-04:
   session revocation requested`. Ignore the unrelated access-review suggestion.
   Set action key `IR-SYN-04/session-revocation`, keep Requested and the exact
   `2026-12-01T09:10:00Z` timestamp, add an uncertainty note, confirm and save.
   Capture the source-linked request and **Execution duration: Not calculable**.
2. **Recorded execution:** in another disposable engagement upload
   `datasets/timeline-execution.txt`. Save the Started and Completed suggestions
   separately under `DEMO-IR-04/session-revocation`, checking the exact excerpts
   and confirmation checkbox for each. Capture **120 seconds**: this is 09:11 to
   09:13, not the 09:10 request time. It is recorded execution time, not proof of
   effective containment.
3. **Conflict:** upload `datasets/timeline-conflict.txt` to that same demo
   engagement and save the 09:14 completion under the same action key. Capture
   **Not calculable** and both completion excerpts. No timestamp is chosen.
4. **Persistence and handover:** restart, reopen the engagement and timeline,
   then download its JSON/Markdown. The existing Evidence Review & Handover
   exports also include the timeline (`schema_version: 3` in JSON).
   Capture the opened handover with provenance and warnings visible.

Keep raw exports and add figure captions identifying the commit, model/backend,
date and synthetic inputs. Browser automation used a disposable stub/hash-stub
environment; do not caption those images as real-Qwen inference evidence.

## Reproducible rule evaluation

```powershell
python -m evaluation.evaluate_timeline
```

Eight AI-assisted predefined fixtures cover request-only, no-start completion,
valid execution, conflicting completion, unknown completion, reversed ordering,
duplicate timestamps and equivalent offsets. This checks deterministic rules
with action grouping and confirmation supplied. It is not event-extraction
precision/recall, unseen-model performance or evidence of analyst time savings.

## Human handover pilot (not yet conducted)

Use the same source material for ordinary written and structured handovers.
Predefine target claim, relevant excerpt or gap, next action and expected time
status. Ask a reviewer to recover those fields without the answer key. Record
correct/assessed targets, critical uncertainty-as-fact errors and, if measured,
elapsed time. Counterbalance order or use equivalent cases to reduce learning
effects. A one-reviewer pilot is descriptive, not a general usability claim.
Keep consent and identities private; publish only consented, anonymised results.