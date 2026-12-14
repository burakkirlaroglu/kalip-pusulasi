# Git & safety rules

## Git

- Never `git commit` unless the user explicitly requests it in that turn.
- Never `git push` unless the user explicitly requests it.
- Never force-push, `git reset --hard`, or otherwise discard user changes
  without explicit request.
- Never modify a remote repository (branches, PRs, issues) unless explicitly
  requested.
- Prefer small, feature-scoped commits over large mixed-purpose ones.
- When a commit is requested, first summarize the changed files and the
  intent of the change before/while writing the commit message.

## Destructive actions on data

- Never delete or recreate the user's persistent SQLite database as a
  shortcut for a schema change. Use guarded, additive migrations (see
  `.claude/rules/vocabulary-data.md` and `CLAUDE.md` → `storage.py`).
- Never delete existing user data files (exported JSON, `.srt` files, etc.)
  without explicit request.

## Secrets (`.env`)

- `.env` is secret. Do not read it, open it, `cat`/`grep`/`sed`/`awk` it, or
  otherwise inspect its contents through any tool, including Python or shell
  expansion.
- Never ask the user to paste, display, or confirm an API key.
- Never print, log, or include an API key or auth header in code, tests,
  commit messages, or chat output.
- `.env.example` is not secret — it is safe to read and edit, and must stay
  in sync with the environment variables the app actually reads (currently:
  `OPENAI_API_KEY`, `OPENAI_MODEL`, `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`,
  `OLLAMA_BASE_URL`, `OLLAMA_MODEL`).
- Never store API keys or other secrets in SQLite, JSON files, or QSettings.
  Secrets are read only from the runtime environment (`.env` via
  `python-dotenv`, loaded once in `app.py::run()`).
- It is fine to check whether an environment variable *exists* (e.g. to
  report provider "configured" status) without ever exposing its value.

These rules are also enforced mechanically for `.env` and its variants via
`.claude/settings.json` (`permissions.deny`) — do not remove or weaken those
deny rules, and do not add `.env.example` to them.
