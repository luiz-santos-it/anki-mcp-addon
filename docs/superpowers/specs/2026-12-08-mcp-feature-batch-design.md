# MCP feature batch — design

## Intent / why

User (concurso Transpetro study) hit real retrabalho using the Anki MCP:
media/SVG in cards, no preview before writing junk notes, no batch edit for
repeated fixes, Cloze type throwing errors, no fuzzy-dup warning, shallow
insights, no undo on destructive ops, and no feedback on what create/update
actually wrote. This batch closes all of those except true semantic
(embedding-based) dup detection, which conflicts with the project's
stdlib-only constraint (CLAUDE.md) and is out of scope.

## Goals

- create_notes/update_note return the full saved note (fields, tags, deck,
  noteId) so the caller can verify without a follow-up search_notes call.
- dry_run mode on create_notes/update_note: nothing written, returns the
  would-be fields + a warnings list (Front==Back, near-duplicate existing
  note, missing tag/source field heuristic).
- Attach external image/audio files to notes (store bytes, reference in
  field HTML) — same pattern as the previously reverted add_audio, generation
  of audio bytes stays outside the addon (Claude/user supplies bytes).
- Inline-SVG and `<img>`/`[sound:]` references already work today via raw
  HTML field values — document this, no code needed for that part.
- Batch find/replace across notes selected by search query, with a preview
  (before/after) and a dry_run flag reusing the same preview shape as above.
- Extend insights.py: filter by deck/tag, add leech count, avg time/card,
  review forecast for next N days.
- note type (model) listing + creation tool (fields + CSS), to get a Cloze
  variant or custom type with a "Fonte" field without hand-editing in Anki UI.
- undo_last_operation tool wrapping Anki's native `mw.col.undo()` checkpoint
  stack — no new data store, reuses existing Anki mechanism.
- noteId stability: already satisfied today (create_notes/search_notes
  already return it, Anki's note id is a stable DB primary key across sync).
  No code change, just confirmed to user.

## Non-goals / anti-goals

- No real semantic (embedding) dup detection — would need a model dependency,
  violates stdlib-only. Dup check here is difflib text-similarity only.
- No in-addon TTS/audio generation — stays external, addon only stores bytes.
- No automatic "repair" of the user's existing broken Cloze notes without
  first seeing the actual error — tool 4 adds a diagnostic (model field/
  template dump) rather than a blind fix.
- No full card-render-to-pixels preview — dry_run returns field content +
  warnings, not a rendered image.

## Constraints

- stdlib only, no new runtime deps (CLAUDE.md).
- All collection access through `mw.col`, routed to Qt main thread by
  server.py (existing pattern, tools stay thread-naive).
- Deck names quoted via tools/search.py:quote_deck(), never raw f-string.
- Tests mock aqt/anki via tests/conftest.py, no real Anki needed to run
  pytest.

## Approach

Single approach per item (no real alternatives once stdlib-only is fixed) —
listed as "my call" below, not a user decision:

1. **Return saved content**: extend create_notes/update_note to build the
   same note-dict shape search_notes already uses. Small, no new file.
2. **dry_run + dup/sanity warnings**: add `dry_run: bool = False` param to
   create_notes/update_note. New `tools/validation.py` with warning checks
   (front==back, difflib ratio vs same-deck/same-type existing notes,
   missing-field heuristic). Reused by batch edit (item 5) for its preview.
3. **Media attach**: new `tools/media.py` with `add_media(note_id, field,
   filename, data_base64)` → `mw.col.media.write_data` + append `<img
   src="...">` or `[sound:...]` depending on extension. CSS sizing handled
   by caller passing `style="max-width:300px"` inline — no model-CSS editor
   needed to hit the 300px criterion.
4. **Batch find/replace**: new tool `batch_update_fields(query, field, find,
   replace, is_regex=False, dry_run=True)` in tools/notes.py, built on
   search_notes + tools/validation.py preview shape.
5. **Insights extension**: add `deck`, `tag`, `days` params to get_insights,
   add leech count (`queue == -1`), avg time/card, due-forecast query —
   all direct SQL on mw.col.db, same pattern as today.
6. **Note type tool**: new `tools/notetypes.py` — `list_note_types()`,
   `create_note_type(name, fields, css="")` via `mw.col.models`. Cloze error
   diagnosis = read-only `get_note_type_info(name)` dumping fields/templates,
   no auto-repair.
7. **Undo**: new tool `undo_last_operation()` calling `mw.col.undo()`,
   returns whatever Anki reports was undone.

## Build order

7 → 1 (already partly done, extend) → 2 → 3 → 4 → 5 → 6.
(Cheapest/lowest-risk first; 4 depends on 2's validation module; 6 last since
it's the most speculative — depends on seeing the actual Cloze error.)

## What's left to the builder

- Exact warning thresholds in validation.py (difflib ratio cutoff, etc.) —
  pick a reasonable default (e.g. ratio > 0.85), note it in the tool
  docstring so the caller knows it's tunable.
- Exact SQL for leech/forecast queries — follow insights.py's existing
  direct-SQL style.
- Register every new tool in __init__.py's tool registry, same pattern as
  existing tools.
- Add tests for every new/changed tool following existing tests/ structure
  (mock-based, no real Anki).
- Update scripts/build_ankiaddon.py's file list if new files are added
  (tools/media.py, tools/notetypes.py, tools/validation.py).
