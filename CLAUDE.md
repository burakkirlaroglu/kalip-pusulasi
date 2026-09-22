# CLAUDE.md

This file provides guidance to Claude Code when working with this repository.

## What this project is

Kalıp Pusulası ("Pattern Compass") is a macOS-first PySide6 desktop application for Turkish learners of English.

Its main purpose is to help users:

1. capture vocabulary and expressions from real subtitle contexts,
2. understand how those words and expressions are used,
3. practice recalling them actively.

The app can:

- watch Apple TV subtitles using live screen capture + OCR,
- load `.srt` / `.vtt` subtitle files,
- detect known words and phrases,
- record subtitle occurrences with previous/current/next context,
- show vocabulary cards,
- provide recall/practice modes,
- organize vocabulary by grammatical category,
- show lexical word families,
- support optional contextual AI analysis through an isolated provider boundary.

The README (`README.md`) is the source of truth for user-facing behavior.

UI strings, user-facing error messages, and user-facing explanations should remain in Turkish unless explicitly requested otherwise.

---

## Detailed rules

This file is the project overview and architectural constitution. Detailed,
repetitive, or checklist-style guidance lives in `.claude/rules/` instead, so
it isn't duplicated across features:

- `.claude/rules/testing.md` — how/when to run tests, headless Qt, mocking
  AI/network boundaries, handling pre-existing failures.
- `.claude/rules/git-safety.md` — commit/push rules, destructive-action
  safety, `.env`/secret handling.
- `.claude/rules/ui.md` — Turkish UI text, widget reuse, presentation
  conventions.
- `.claude/rules/vocabulary-data.md` — the `Word` card model, `word_family`,
  `related_usages`, canonical-vs-matched text, occurrence snapshots.
- `.claude/skills/feature/SKILL.md` — the standard workflow for implementing
  a non-trivial feature (inspect → smallest change → test → report).

## Development philosophy

Prefer small, incremental, testable changes.

The existing Subtitle Tracker is considered stable: do not modify subtitle
detection, matching, capture, queueing, or occurrence behavior unless the
requested feature genuinely requires it.

Prefer adding new functionality through separate modules/services/pages
rather than expanding already-large modules.

For the step-by-step workflow to follow on any non-trivial change, use the
`feature` skill (`.claude/skills/feature/SKILL.md`).

---

## Commands

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

Supported Python versions:

- Python 3.11
- Python 3.12

Python 3.13+ is not currently targeted.

Run the app:

```bash
python main.py
```

Run all tests:

```bash
python -m unittest discover -s tests -v
```

Run a single test file:

```bash
python -m unittest tests.test_core -v
```

Run a single test:

```bash
python -m unittest tests.test_core.CoreTests.test_boundaries_and_variants -v
```

Run UI tests headlessly:

```bash
QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -v
```

The `pyobjc-framework-*` dependencies are macOS-only.

`test_ui.py` uses `FakeMacEngine` so most UI behavior can be tested without invoking real ScreenCaptureKit/Vision APIs.

---

# Architecture

## High-level flow

```text
main.py
   ↓
app.py / MainWindow
   ↓
UI modules
   ├── widgets.py
   ├── vocabulary_lab.py
   ├── contexts_window.py
   └── study_mode.py (separate top-level window, not a tab)
   ↓
application/domain services
   ├── core.py
   ├── occurrence_tracker.py
   ├── word_families.py
   ├── ai_analysis.py   (legacy stub boundary, used by contexts_window.py)
   └── ai_providers.py  (pluggable OpenAI/Anthropic/Ollama, used by study_mode.py)
   ↓
storage.py
   ↓
SQLite
```

Live subtitle capture additionally uses:

```text
app.py
   ↓
worker.py
   ↓
mac_capture.py
```

---

## `core.py`

Dependency-free domain logic.

It must remain independent from:

- PySide6
- sqlite3
- network clients
- macOS APIs

It contains:

### `Word`

Core vocabulary/card dataclass and validation. Field-level semantics
(`category`, `is_phrase`, `word_family`, `related_usages`, canonical term vs.
actual matched text) are documented in `.claude/rules/vocabulary-data.md`.

### Matching

`match_words` / `find_matches` perform case-insensitive, whole-word/phrase,
longest-match-first, non-overlapping, alias-aware matching with known-word
filtering and dedup by word ID (see Key Invariants below). Legacy contextual
cards shaped like `at +` / `to +` / `for +` / `by +` / `with +` are excluded
from normal matching.

`find_matches` already computes the exact match span (`start`/`end`) used
anywhere a UI needs to highlight the specific occurrence — never add a
second matcher for that.

### `MatchQueue`

FIFO queue used while subtitles are being processed.

Handles:

- dwell timing,
- reveal order,
- stale-card removal.

### `RecallDeck`

Shuffle-based recall queue.

This is NOT a true spaced-repetition algorithm.

Do not describe or redesign it as SM-2/SRS unless explicitly requested.

`again()` reinserts a card several positions ahead.

### Subtitle parsing

`parse_subtitles`, `parse_time`, and `format_time` handle permissive SRT/VTT parsing.

### Bulk parsing

Bulk input must remain atomic (all-or-nothing) — see
`.claude/rules/vocabulary-data.md`.

---

## `storage.py`

Owns persistent SQLite storage.

Default macOS path:

```text
~/Library/Application Support/KalipPusulasi/words.sqlite3
```

Major data areas include:

- `words`
- `seen`
- `metadata`
- `subtitle_source`
- `subtitle_segment`
- `card_occurrence`
- AI analysis cache

The `words` model's grammatical/learning fields are documented in
`.claude/rules/vocabulary-data.md`.

Database migrations must remain backwards-compatible with existing user
databases. Do not delete or recreate the user's database to introduce
schema changes (see `.claude/rules/git-safety.md`).

### Seed data

`starter_words.json` contains initial cards. Initial seed behavior is
tracked through metadata; deleted seed cards should not automatically
reappear.

### Imports and batch writes

Batch mutations (bulk addition, JSON import, upsert batches) must validate
the complete input before committing — see `.claude/rules/vocabulary-data.md`.

---

## `occurrence_tracker.py`

`OccurrenceTracker` records where vocabulary appears in subtitles.

An occurrence may include:

- previous subtitle
- current subtitle
- next subtitle
- source information
- card reference

It also manages occurrence/reveal behavior for live and subtitle-file sessions.

Live sessions use synthetic subtitle sources.

Subtitle files use stable source identities so reopening the same subtitle file does not create unnecessary duplicate source data.

Do not change this behavior for unrelated learning features.

---

## `mac_capture.py`

macOS capture/OCR layer.

Uses:

- ScreenCaptureKit
- Vision

PyObjC imports should remain lazy so non-Mac test environments can import the rest of the project.

`check_support()` must run before relying on macOS-specific APIs.

---

## `worker.py`

Runs capture/OCR work outside the Qt UI thread.

Uses:

- `QObject`
- `QThread`
- completion signals
- request tokens

The token mechanism prevents stale capture results from being applied after capture has stopped or restarted.

Preserve this stale-result protection.

---

## `widgets.py`

Contains reusable Qt widgets extracted from the main UI (`Card`,
`LearningCardView`, `WordFamilySection`, `RelatedUsagesSection`,
`ContextSnapshotView`, etc.). Keep reusable widgets here when doing so
avoids circular imports or duplication. UI conventions (Turkish text,
widget reuse, no business logic in widgets) are in `.claude/rules/ui.md`.

---

## `app.py`

Owns application composition and the main `MainWindow`.

It wires together:

- storage
- subtitle tracking
- recall
- vocabulary management
- context browsing
- Vocabulary Lab
- word-family provider
- AI-analysis provider

Avoid growing `app.py` with feature-specific business logic.

New feature logic should generally live in dedicated modules and be wired here.

---

# Learning features

## Subtitle Tracker

The Subtitle Tracker is existing, stable functionality.

It captures/detects vocabulary from:

- live OCR,
- SRT/VTT playback.

This feature must remain functional while new learning features are added.

Treat it primarily as the **Capture** layer of the application.

---

## Contexts

`contexts_window.py` allows users to inspect recorded subtitle occurrences.

The context system is part of the **Understand** layer.

When possible, context browsing should use existing occurrence records instead of re-processing subtitle files.

---

# AI Context Analysis

`ai_analysis.py` defines the original, minimal architectural boundary for
contextual AI analysis (`AiAnalyzer` protocol, `NullAiAnalyzer` offline
stub), still used by the Contexts window's "AI ile açıkla" button.

`ai_providers.py` + `study_mode.py` implement the newer, pluggable
multi-provider version (OpenAI / Anthropic / Ollama) used by the Study Mode
window, with provider selection, an explicit `.env`-based configuration, and
a content-hash cache (`context_ai_cache`) keyed on
target+context+provider+model+prompt version. Both boundaries share the
same rules below.

AI analysis is always initiated explicitly by the user.

It must NEVER run automatically during:

- live subtitle capture,
- OCR,
- SRT playback,
- matching,
- occurrence recording.

Expected input may include:

- selected vocabulary term or phrase,
- previous subtitle line,
- current subtitle line,
- next subtitle line.

Expected output may explain:

- meaning in this context,
- grammatical role,
- why the specific form/expression is used,
- idiom/phrasal-verb/expression classification when relevant,
- short Turkish explanation,
- one or two similar English examples.

## Network/privacy rule

The core application must remain usable without API keys, cloud services,
or network access. AI functionality must remain behind an explicit provider
abstraction; default/offline operation must not make network calls, and a
cloud provider is opt-in only. AI results should be cacheable so repeated
inspection doesn't re-call the provider. Provider-specific code must not
leak into subtitle tracking or core domain logic.

Secret/API-key handling rules (never read `.env`, never store keys outside
the runtime environment, etc.) are in `.claude/rules/git-safety.md`.

---

# Word Families

`word_families.py` owns lexical/derivational word-family lookup (e.g.
`succeed` → `success` → `successful` → `successfully`). Field-level
semantics and what does/doesn't count as a word family are documented in
`.claude/rules/vocabulary-data.md`.

## Provider model

Word-family lookup must remain behind a provider/service abstraction (e.g.
`StaticDatasetProvider` over `word_family_dataset.json`). The dataset is
reference data — it is NOT automatically imported into the user's
vocabulary, and lookup must work from any known family member, not only the
family's root. Future providers (larger datasets, user-defined families,
AI-backed lookup) should not be implemented unless explicitly requested.

---

# Vocabulary Lab

`vocabulary_lab.py` owns category-based active recall.

Vocabulary Lab is separate from the existing Recall feature.

Its purpose is targeted practice by category.

Current practice filters are Verbs / Nouns / Adjectives / Adverbs / Phrases.
The `category` vs. `is_phrase` distinction behind these filters is
documented in `.claude/rules/vocabulary-data.md` — do not collapse Phrase
into the grammatical-category enum.

Vocabulary Lab may reveal related Word Family information, reusing the same
`LearningCardView`/`WordFamilySection` widgets Study Mode uses (see
`.claude/rules/ui.md`).

Cards already marked as known are excluded from normal Lab practice unless a future feature explicitly provides an "include known" option.

Do not add:

- SM-2
- spaced-repetition scheduling
- streak systems
- learning dashboards

unless explicitly requested.

---

# Product model

Think of the application as three stages:

```text
CAPTURE
Subtitle Tracker
      ↓
UNDERSTAND
Occurrences / Context / optional AI analysis
      ↓
PRACTICE
Recall / Vocabulary Lab / Word Families
```

New features should generally reinforce one of these stages rather than creating unrelated workflows.

---

# Key invariants

Preserve all of the following unless the user explicitly requests otherwise:

1. `core.py` stays dependency-free.
2. Subtitle matching remains whole-word/phrase and case-insensitive.
3. Longest valid match wins.
4. Matching remains non-overlapping.
5. Existing Subtitle Tracker behavior stays stable.
6. Batch mutations remain all-or-nothing.
7. Existing user databases must remain migratable.
8. Default application operation remains offline.
9. Network/cloud functionality must be explicit opt-in.
10. AI is never called automatically during subtitle tracking.
11. Word Family data is reference data, not automatic vocabulary insertion.
12. Phrase and grammatical part-of-speech remain separate concepts.
13. Existing Recall functionality must not be silently replaced by Vocabulary Lab.
14. UI-facing text remains Turkish unless explicitly requested otherwise.

---

# Before implementing a feature

Use the `feature` skill (`.claude/skills/feature/SKILL.md`) for the standard
inspect → smallest change → test → report workflow. See
`.claude/rules/testing.md` for testing behavior and
`.claude/rules/git-safety.md` for commit/push and secret-handling rules.
