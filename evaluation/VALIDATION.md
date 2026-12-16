# Validation record

## Completed paired model run and assessment — 15 December 2026

Final results-package regression run: **305 passed**, two existing FastAPI
deprecation warnings, 31.59 seconds. Eleven focused viewer/runner/scorecard tests
also passed. All 16 copied raw JSON hashes and the score-sheet hash were verified.
The offline viewer was served only on loopback for Chromium verification: all 15
case sections and aggregate table matched summary.json, with zero script elements.
The simple preview server returned a favicon 404; this is not an inference or
application error. It was stopped after inspection.

The package in `evaluation/results/paired-20261215` preserves 15 actual answer
pairs and original metadata byte-for-byte, plus reconciled scores and per-answer
reasons. Generation completed on local Qwen3.5-4B, eight requested GPU layers,
4096 context and a 320-token budget. The assessment method and its limitations
are documented in the results package README. Core answers were 12/15 baseline and 10/15 enhanced:
one improved, three regressed, eleven unchanged. Four metric judgments remain
unassessed; see the package methodology for denominators and truncation limits.
This replaces the earlier pending status of the fixed-evidence prompt comparison,
not the pending live retrieval study, human pilot or first-time installation.

GPU repair was local: same-version 0.3.36 CUDA wheel plus runtime DLLs, with CPU
package backup. A separate verbose smoke test logged eight of 33 Qwen layers
offloaded on the GTX 1650 and returned OK; Fortis's own 4096-context smoke test
also returned OK. GPU capability returned True and the post-repair suite passed
304 tests. These local dependency repairs are not recreated by checking out Git.

## Timeline increment — 15 December 2026

- Backend/domain progress commit `a18212d`: 16 focused tests passed.
- Workspace/export progress commit `be5ec2c`: 33 timeline/review tests passed.
- Fractional-second ordering and side-by-side conflicts: `e9cce38`.
- Human scorecard and deterministic fixtures: `2547815`.
- Full isolated offline suite including prompt-run interruption/metadata tests:
  **304 passed**, two existing FastAPI startup-event deprecation warnings,
  33.85 seconds in this environment. The earlier timeline run was 302/302.
- Eight predefined timeline rule fixtures passed (8/8). Supplied action grouping
  and analyst confirmation mean this is not extraction or model accuracy.
- Chromium on disposable data with stub inference/hash-stub embeddings: saved a
  Harbour request, reopened it, downloaded JSON, and observed no duration. Dialog
  overflow checks passed at 320, 768 and 1200 CSS pixels. Initial page lookup of
  an unset active engagement produced existing 404s; later loaded-engagement
  checks had no console errors. No new JavaScript error was observed.
- Added the synthetic start/end fixtures through upload and browser controls:
  09:11 start and 09:13 completion yielded 120 seconds. Adding the same action's
  09:14 completion blocked the duration and showed both source excerpts.
- The first browser suggestion was an unrelated access-review completion. It
  was deliberately removed from the disposable test and replaced by the correct
  revocation candidate. This illustrates why extraction and action identity need
  human review; suggestions must not be treated as automatic incident facts.
- CLI smoke check: a blank paired-score template reported 30 missing answers,
  zero assessed pairs, pending metric denominators and null rates, not failures.

Still pending: scored 15-case local model comparison, real-embedding retrieval
evaluation, authoritative citation review, manual handover pilot, first-time
dependency installation and final real-model desktop screenshots/video. Nothing
in these results proves that prompt changes reduced unsupported model claims.

## Earlier validation (working tree before timeline)

Working tree based on `9b1a62cb0fda88caa58a3a5f9238a7025dadaaec`, Windows,
Python 3.13.2. `git ls-remote` returned this commit for `origin/main`; the
current changes are not part of that commit.

## Automated suite

```powershell
$env:FORTIS_DATA_DIR = Join-Path $env:TEMP ('fortis-test-' + [guid]::NewGuid())
$env:FORTIS_LLM_BACKEND = 'stub'
& .\.venv\Scripts\python.exe -m pytest desktop/tests -q
```

274 passed, two existing FastAPI startup-event deprecation warnings. Initial
explicit-stub run had ten failures because tests with mocked inference expected
rendering while the runtime guard correctly blocked placeholder reports. Test
fixtures now isolate renderer contracts from the guard tests. The runtime guard
was not removed or weakened.

## Browser and persistence checks

- Chromium, disposable stub-backed engagement: saved an exact claim and
  evidence gap; dismissed with Escape; reopened and saw the persisted gap;
  verified that both export links returned HTTP 200 with the saved gap.
  Dialog bounds passed at 320, 768 and 1200 CSS pixels. The console logged the
  existing 404 for looking up an active engagement before one was selected.
- Separate disposable Windows process run: real `Qwen3.5-4B-Q4_K_M.gguf`
  via llama.cpp, `FORTIS_N_GPU_LAYERS=0`, configured context 4096, temperature
  0, 64-token generation budget. Generated a short controlled answer, saved a
  review, and started another process with the same data root. REST read and
  Markdown/JSON export preserved the answer and matched both integrity checks.
  Replacing the indexed chunk made the review `changed`; clearing the test
  engagement's documents made it `missing` with reassessment required. This
  exercised restart via the API, not a real-model Chromium walkthrough. The
  check used hash-stub embeddings and is not a retrieval-quality test.
- A clean Windows clone of the published commit booted under the existing
  Python environment with temporary data and the stub backend. The home,
  health and model-status endpoints returned HTTP 200. This did not exercise
  a fresh dependency install, first-time model download or desktop launcher.

## Evaluation boundary

The five-case replay achieved 5/5 traceable targets (four matching excerpts,
one explicit gap). The answer-only control was 0/5 because it had no exports.
This demonstrates that saved reviews survive export. It does not show that the
model made fewer unsupported claims or that analysts worked faster. The prompt
regression confirms the system instruction and untrusted document do not share
the system message; it does not prove prompt-injection resistance.