# Testing rules

Applies to all work in this repository. See `CLAUDE.md` → Commands for the exact
`unittest` invocations (single test, single file, full discovery, headless Qt).

## Order of testing

1. Run the most targeted unit test(s) for the exact code you changed first
   (e.g. a single `test_core.py` test).
2. Then run the relevant UI/integration test file (`test_ui.py`,
   `test_study_mode.py`, etc.) if the change touches Qt widgets, `app.py`, or
   `study_mode.py`.
3. Only run the full regression suite when the change touches shared/core
   code (`core.py`, `storage.py`, `occurrence_tracker.py`, widgets shared
   across screens) or when you are about to report a feature as complete.

## Qt / headless

- UI tests must be runnable headlessly: `QT_QPA_PLATFORM=offscreen python -m
  unittest discover -s tests -v`.
- `test_ui.py` uses `FakeMacEngine` so capture/OCR-dependent behavior can be
  tested without real ScreenCaptureKit/Vision calls. Prefer the same
  fake/recording-double pattern for any new hardware- or OS-dependent code.

## AI / network boundaries

- Unit and UI tests must never make real network calls or call a real AI
  provider (OpenAI/Anthropic/Ollama). Inject a fake/recording provider at the
  `AIProvider`/`AiAnalyzer` boundary instead.
- Never require a real API key to make a test pass.

## Failure handling

- If a test fails or hangs for reasons unrelated to the current change,
  report it separately in your summary — do not silently ignore it, and do
  not fix it as a side effect unless asked.
- Never modify unrelated production behavior solely to make a broken or
  unrelated test pass.
- Preserve existing test behavior/assertions unless the requested feature
  intentionally changes that behavior — if it does, say so explicitly.

## Adding tests

- Add or update targeted tests for the exact surface you changed before
  declaring a feature done.
- Reuse existing test fixtures/fakes (e.g. `FakeMacEngine`,
  `_RecordingFakeProvider`-style doubles) rather than inventing new ones per
  test file.
