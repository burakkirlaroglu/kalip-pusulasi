# UI rules

Applies to: `app.py`, `widgets.py`, `study_mode.py`, `vocabulary_lab.py`,
`contexts_window.py`, and any other PySide6 UI module.

- User-facing UI text, labels, and error/explanation messages are Turkish
  unless there is a strong existing reason otherwise (e.g. a raw provider
  error string).
- Prioritize readability and learning UX over cramming in information — a
  clear, spaced-out card beats a dense one.
- Prefer reusable PySide6 widgets in `widgets.py` (e.g. `Card`,
  `LearningCardView`, `WordFamilySection`, `RelatedUsagesSection`,
  `ContextSnapshotView`) over duplicating rendering logic in each screen.
- Widgets render and emit signals; they must not contain business logic
  (matching, storage access, AI-provider calls). That logic belongs in
  `core.py`, `storage.py`, `occurrence_tracker.py`, or a provider module, and
  gets wired in by the owning screen/`app.py`.
- Shared rich-card rendering (word family, related usages) must be reused
  between Vocabulary Lab and Study Mode via the same widget, not
  reimplemented per screen.
- Hide empty optional sections cleanly (e.g. no Word Family panel at all
  when a card has none) rather than showing an empty box or placeholder.
- Use scrolling for long content rather than shrinking fonts or truncating
  text.
- Keep English examples visually primary and Turkish translations visually
  secondary (smaller/muted), consistent with the app's learn-in-English
  intent.
- Avoid debug- or admin-looking UI: no raw field names, no exposed internal
  values (e.g. never show raw `match_start`/`match_end` indices to the
  user), no placeholder-looking "TODO" states in shipped UI.
- Preserve existing Subtitle Tracker UI behavior (Mini Mode, dwell/reveal
  timing) — new UI work must not change it as a side effect.
- Do not duplicate matching logic in UI code. If a UI needs match span
  information (e.g. to highlight an occurrence), thread it through from
  `core.find_matches` / `OccurrenceTracker`, never re-search text in a
  widget.
