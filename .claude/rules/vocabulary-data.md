# Vocabulary/domain data model

Defines the `Word` card model and related occurrence/context semantics owned
by `core.py` and `storage.py`. See `CLAUDE.md` for the module-level
architecture; this file is the field-level reference.

## `Word` fields

- `id` — primary key.
- `term` — canonical surface form (e.g. `"figure out"`, `"succeed"`).
- `meaning` — short Turkish meaning.
- `explanation` — Turkish usage explanation.
- `example` — one English example sentence.
- `translation` — Turkish translation of `example`.
- `aliases` — surface-form variants that should also match (inflections,
  pronoun variants, etc.), e.g. `"get his hands on"` has aliases
  `"get my hands on"`, `"got his hands on"`, etc. Pure string-matching
  surface forms, not a semantic relation.
- `known` — user has marked this card as learned; excluded from
  recall/practice queues.
- `category` — single grammatical category: `""` / `verb` / `noun` /
  `adjective` / `adverb`. Lowercase values only (`core.CATEGORIES`).
- `is_phrase` — boolean, independent of `category`. A card can be both
  `category="verb"` and `is_phrase=True` (e.g. a phrasal verb). Never
  collapse `is_phrase` into the category enum.
- `word_family` — optional, see below.
- `related_usages` — optional, see below.

All optional fields must default cleanly when absent so existing cards and
older exported JSON without them remain valid (`Word.from_dict` defaulting,
not a migration requirement).

## `word_family` (lexical/derivational forms)

Optional. Represents related grammatical forms of the *same root*, e.g.:

```text
succeed       -> verb
success       -> noun
successful    -> adjective
successfully  -> adverb
```

- A family does not need to contain all four roles; missing forms are
  omitted, never invented.
- Family members are reference/learning data shown alongside a card — they
  do not automatically become user cards.
- This is not primarily about inflection (`figure out` / `figured out` /
  `figuring out` is not a word family) — that case belongs to `aliases` or
  `related_usages`, not `word_family`.

## `related_usages` (contextual/grammar/pattern variants)

Optional. Represents pattern/grammar variants of an expression, e.g.
`used to` / `be used to` / `get used to`. Each item may contain:

- `title`
- `pattern`
- `meaning`
- `example`
- `translation`

## Canonical term vs. actual subtitle match

`Word.term` is the canonical/dictionary form. What actually appeared in a
subtitle can differ (inflection, pronoun substitution, alias match):

```text
canonical_term: figure out
matched_text:   figured it out
```

`core.find_matches` already computes the exact match span (`start`, `end`)
against the source text — never re-derive this with a second matcher.
`matched_text` is derived from that span, not from `term`.

## Occurrence / context snapshot

A recorded occurrence (`card_occurrence` in storage, `ContextAnalysisRequest`
in memory) may carry:

- previous subtitle
- current subtitle
- next subtitle
- matched text
- match span (`match_start`, `match_end`) into the current subtitle

AI analysis and Study Mode must operate on this frozen occurrence snapshot,
not the latest live subtitle — a new subtitle arriving must never change
what is being analyzed/displayed for an already-selected occurrence.

## Batch mutations

Bulk addition, JSON import, and upsert batches must validate the complete
input before writing anything (all-or-nothing). Do not partially persist a
malformed batch, and do not add new destructive shortcuts (e.g. wiping a
table) to work around a validation failure.
