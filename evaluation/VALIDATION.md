# Validation record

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