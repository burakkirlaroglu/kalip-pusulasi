---
name: feature
description: Standard workflow for implementing a non-trivial feature or change in Kalıp Pusulası — inspect, plan the smallest change, implement, test, report. Use whenever asked to add or modify app behavior.
---

# Feature development workflow

This is a checklist for how to work, not project-specific rules. For
project context and constraints, see `CLAUDE.md` and `.claude/rules/`
(`testing.md`, `git-safety.md`, `ui.md`, `vocabulary-data.md`).

1. **Inspect first.** Read the actual current implementation of every file
   the change will touch before writing any code. Don't assume behavior
   from memory or naming.
2. **Explain the current flow briefly.** State, in a sentence or two, how
   the relevant code currently works so the reasoning behind your change is
   checkable.
3. **Find the smallest backwards-compatible change.** Prefer extending an
   existing data shape, function, or widget over introducing a new
   abstraction, table, or module.
4. **Reuse before adding.** Check for an existing component/service/pattern
   that already does something close (a widget, a provider protocol, a
   storage method) before creating a new one.
5. **Avoid unrelated refactors.** Don't clean up, rename, or restructure
   code the task didn't ask you to touch.
6. **Implement only the requested scope.** No speculative options, flags,
   or generality beyond what was asked.
7. **Add or update targeted tests** for the exact surface you changed.
8. **Run targeted tests first** (the specific test/file for the change).
9. **Run broader regression tests** when the change touches shared/core
   code, per `.claude/rules/testing.md`.
10. **Report pre-existing failures/hangs separately** — never silently fix
    or paper over something unrelated to the current task.
11. **Summarize changed files and state/data flow** — what changed, and how
    data moves through the new/modified path end to end.
12. **Call out migration/backwards-compatibility risks** — schema changes,
    changed tuple/return shapes, changed function signatures — anything
    that could break another call site or an existing user database/export.
13. **Stop before committing.** Do not `git commit` or `git push` unless
    explicitly asked in that turn (see `.claude/rules/git-safety.md`).
