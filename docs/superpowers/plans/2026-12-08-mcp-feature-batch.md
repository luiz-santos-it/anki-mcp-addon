# MCP Feature Batch Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Close the retrabalho gaps reported for the Anki MCP (no feedback on
writes, no preview, no batch edit, shallow insights, no note-type tooling,
no undo, no media attach) while staying inside the project's existing
patterns and constraints.

**Architecture:** Each feature is a small addition to the existing
`tools/*.py` module layout, registered in `__init__.py`'s `_register_tools()`
exactly like the current tools. No new runtime dependencies, no change to
`server.py`/`protocol.py`/thread routing.

**Tech Stack:** Python stdlib only (`difflib`, `base64`), existing
`mw.col` Anki API, pytest + `unittest.mock` following `tests/conftest.py`.

**Spec:** `docs/superpowers/specs/2026-12-08-mcp-feature-batch-design.md`

## Global Constraints

- stdlib only, no new runtime dependency (no TTS generation, no fuzzy-match
  library beyond `difflib`).
- All collection access stays in `tools/*.py` functions called with `mw.col`
  already bound — no threading/Qt code in any task (server.py already routes
  to the main thread).
- Deck names in any new/changed Anki search query go through
  `tools/search.py:quote_deck()`, never raw f-string interpolation.
- Every new tool is registered in `__init__.py::_register_tools()` with a
  JSON Schema `inputSchema`, same shape as existing tools.
- Every new/changed `tools/*.py` file that ships in the add-on is added to
  `scripts/build_ankiaddon.py`'s `FILES` list.
- Tests use the existing `col`/`mw_mock` fixtures from `tests/conftest.py`;
  no real Anki import.
- No audio-generation code of any kind (English TTS) — out of scope per
  explicit user instruction; media task only stores caller-supplied bytes.

## Review Focus

- Empty/whitespace-only `find` string in batch find/replace: must not match
  everything in every field and corrupt all selected notes — needs an
  explicit reject.
- `dry_run=True` on create_notes/update_note must guarantee **zero** calls
  to `mw.col.add_note` / `mw.col.update_note` — a dry run that writes is
  worse than no dry run at all.
- Duplicate-check in dry_run comparing a note against itself (when
  update_note dry-runs an existing note) must not flag the note as its own
  duplicate.
- `undo_last_operation` when there is nothing to undo (fresh collection,
  undo stack empty) must return a clear "nothing to undo" result, not raise
  or silently no-op without telling the caller.
- `create_note_type` called with a name that already exists must error
  clearly instead of silently overwriting or duplicating the model.

---

## File Structure

- Modify `tools/notes.py` — `create_notes`/`update_note` return full note
  content; add `dry_run` param to both; add `batch_update_fields`.
- Create `tools/validation.py` — pure functions: `front_equals_back`,
  `find_near_duplicates`, `missing_field_warning`. No `mw` import needed
  except for the duplicate scan (reads existing notes), so it takes note
  data in, not `mw.col` directly — callers in `notes.py` pass already-fetched
  candidate notes.
- Create `tools/media.py` — `add_media(note_id, field, filename, data_base64)`.
- Create `tools/notetypes.py` — `list_note_types()`, `create_note_type(...)`,
  `get_note_type_info(name)`.
- Create `tools/ops.py` — `undo_last_operation()`.
- Modify `tools/insights.py` — add `tag`/`days` params, leech count, avg
  time/card, review forecast.
- Modify `__init__.py` — register all new/changed tools.
- Modify `scripts/build_ankiaddon.py` — add new files to `FILES`.
- Tests: `tests/test_notes.py` (extend), `tests/test_validation.py`,
  `tests/test_media.py`, `tests/test_notetypes.py`, `tests/test_ops.py`,
  `tests/test_insights.py` (extend).

---

### Task 1: `undo_last_operation` tool

**Files:**
- Create: `tools/ops.py`
- Test: `tests/test_ops.py`
- Modify: `__init__.py` (register tool, import `tools.ops as _ops`)

**Interfaces:**
- Produces: `ops.undo_last_operation() -> dict` with keys
  `{"undone": bool, "operation": str | None}`. `operation` comes from
  whatever Anki's undo status reports (`mw.col.undo_status().undo` — a
  string describing the pending undo action, or empty/None if none).

- [ ] **Step 1: Write failing tests**

```python
def test_undoes_when_something_pending(col):
    col.undo_status.return_value = MagicMock(undo="Add Note")
    result = undo_last_operation()
    col.undo.assert_called_once()
    assert result == {"undone": True, "operation": "Add Note"}

def test_reports_nothing_to_undo(col):
    col.undo_status.return_value = MagicMock(undo="")
    result = undo_last_operation()
    col.undo.assert_not_called()
    assert result == {"undone": False, "operation": None}
```

- [ ] **Step 2: Run `pytest tests/test_ops.py -v`, expect FAIL (module/function not found)**

- [ ] **Step 3: Implement `undo_last_operation()` in `tools/ops.py`**

Check `mw.col.undo_status().undo` truthiness before calling `mw.col.undo()`;
return the dict shape from Interfaces.

- [ ] **Step 4: Run `pytest tests/test_ops.py -v`, expect PASS**

- [ ] **Step 5: Register tool `undo_last_operation` in `__init__.py`**

Description: "Undo the most recent collection-changing operation (note
add/edit/delete, move, tag change). Returns what was undone, or that there
was nothing to undo." Empty input schema (`{"type": "object", "properties": {}}`),
handler `lambda a: _ops.undo_last_operation()`.

- [ ] **Step 6: Add `tools/ops.py` to `scripts/build_ankiaddon.py` FILES**

- [ ] **Step 7: Run full `pytest`, expect PASS**

- [ ] **Step 8: Commit**

```bash
git add tools/ops.py tests/test_ops.py __init__.py scripts/build_ankiaddon.py
git commit -m "feat: add undo_last_operation tool"
```

---

### Task 2: create_notes/update_note return saved content

**Files:**
- Modify: `tools/notes.py:21-64` (`create_notes`, `update_note`)
- Modify: `tests/test_notes.py` (existing `TestCreateNotes`/`TestUpdateNote`
  assertions on return shape)
- Modify: `__init__.py:66-81` (`update_note` registration — now has a
  non-null result)

**Interfaces:**
- Produces: a shared note-dict shape, matching what `search_notes` already
  emits: `{"noteId": int, "modelName": str, "fields": dict, "tags": list,
  "cards": list}`. Factor this out as `tools/notes.py::_note_to_dict(note) -> dict`
  (reuse from `search_notes` too, to kill the duplication).
- `create_notes(notes_input: list) -> dict` now returns
  `{"created": [note_dict, ...], "errors": [...]}` — `created` holds full
  note dicts, not just ids (note: this changes the existing `created` shape
  from `list[int]` to `list[dict]`; the id is still present as `note_dict["noteId"]`).
- `update_note(note_id: int, fields: dict) -> dict` now returns the updated
  note dict directly (previously returned `None`).
- **Bug fix, reported by user as real-world retrabalho**: `create_notes`
  currently does `deck = n.get("deck", "Default")` (tools/notes.py:27),
  silently falling back to the Default deck when `deck` is missing or
  empty — even though the tool's JSON schema already marks `deck` as
  required. A caller (human or LLM) that omits/blanks it gets no error,
  just a card quietly misfiled into Default, discovered only later. Fix:
  treat a missing or blank (after `.strip()`) `deck` the same as any other
  per-note problem — append `f"{label}: deck is required"` to `errors` and
  `continue`, same pattern already used for unknown noteType / model not
  found. No silent default.

- [ ] **Step 1: Write failing tests in `tests/test_notes.py`**

```python
def test_creates_basic_note_returns_full_note(col):
    fake_note = MagicMock()
    fake_note.id = 200
    fake_note.note_type.return_value = {"name": "Basic"}
    fake_note.items.return_value = [("Front", "F"), ("Back", "B")]
    fake_note.tags = []
    fake_note.card_ids.return_value = [1]
    col.models.by_name.return_value = {"name": "Basic"}
    col.decks.id.return_value = 1
    col.new_note.return_value = fake_note

    result = create_notes([{"noteType": "Basic", "deck": "Default", "front": "F", "back": "B"}])

    assert result["created"] == [{
        "noteId": 200, "modelName": "Basic",
        "fields": {"Front": "F", "Back": "B"}, "tags": [], "cards": [1],
    }]

def test_update_note_returns_updated_note(col):
    fake_note = MagicMock()
    fake_note.note_type.return_value = {"name": "Basic"}
    fake_note.items.return_value = [("Front", "new front")]
    fake_note.tags = []
    fake_note.card_ids.return_value = [5]
    col.get_note.return_value = fake_note

    result = update_note(101, {"Front": "new front"})

    assert result["fields"] == {"Front": "new front"}
    assert result["cards"] == [5]
```

- [ ] **Step 2: Run `pytest tests/test_notes.py -v`, expect FAIL on the two new tests
  (and on any pre-existing test asserting `result["created"] == [200]` /
  `update_note(...) is None` — update those assertions to the new shape as
  part of this step, since they're asserting the old contract)**

- [ ] **Step 3: Extract `_note_to_dict(note) -> dict` in `tools/notes.py`,
  use it from `search_notes`, `create_notes`, and `update_note`**

`create_notes` appends `_note_to_dict(note)` to `created` instead of `note.id`.
`update_note` calls `mw.col.update_note(note)` then `return _note_to_dict(note)`.

- [ ] **Step 4: Run `pytest tests/test_notes.py -v`, expect PASS**

- [ ] **Step 5: Update `__init__.py`'s `update_note` tool description to
  note it returns the saved note** (one line, no schema change needed —
  output isn't schema-validated here)

- [ ] **Step 6: Run full `pytest`, expect PASS**

- [ ] **Step 7: Commit**

```bash
git add tools/notes.py tests/test_notes.py __init__.py
git commit -m "feat: create_notes/update_note return the saved note content"
```

---

### Task 3: validation module (dup/sanity checks) + dry_run on create_notes/update_note

**Files:**
- Create: `tools/validation.py`
- Test: `tests/test_validation.py`
- Modify: `tools/notes.py` (`create_notes`, `update_note` gain `dry_run` param)
- Modify: `tests/test_notes.py` (dry_run tests)
- Modify: `__init__.py` (schema: add `dryRun` boolean param to both tools)

**Interfaces:**
- Consumes: `_note_to_dict` from Task 2.
- Produces:
  - `validation.front_equals_back(fields: dict, front_key: str, back_key: str) -> str | None` —
    returns a warning string if `fields[front_key].strip() == fields[back_key].strip()`
    (case-sensitive, exact after strip), else `None`.
  - `validation.find_near_duplicates(candidate_text: str, existing: list[dict], threshold: float = 0.85) -> list[dict]` —
    `existing` is a list of `{"noteId": int, "text": str}`; returns the
    entries where `difflib.SequenceMatcher(None, candidate_text, text).ratio() >= threshold`,
    sorted by ratio descending. Each returned dict gets a `"ratio"` key added.
  - `validation.missing_field_warning(fields: dict, required_key: str) -> str | None` —
    returns a warning if `required_key` not in `fields` or its stripped
    value is empty, else `None`.
- `create_notes(notes_input: list, dry_run: bool = False) -> dict` — when
  `dry_run` is True, never calls `mw.col.add_note`; `created` entries become
  `{"fields": ..., "tags": ..., "deck": ..., "warnings": [str, ...]}` (no
  `noteId`/`cards`, since nothing was written). Duplicate scan compares the
  candidate's primary text field (`Front` for Basic, `Text` for Cloze)
  against existing notes of the same model in the same deck, fetched via
  `mw.col.find_notes(f"deck:{quote_deck(deck)} note:{model_name}")` then
  `mw.col.get_note(nid)`.
- `update_note(note_id: int, fields: dict, dry_run: bool = False) -> dict` —
  when `dry_run` is True, never calls `mw.col.update_note`; returns
  `{"noteId": note_id, "fields": merged_fields, "warnings": [...]}` where
  `merged_fields` is the note's current fields overlaid with the requested
  `fields` (what the note *would* look like). Duplicate scan excludes
  `note_id` itself from `existing`.

- [ ] **Step 1: Write failing tests for `tools/validation.py`**

```python
def test_front_equals_back_flags_exact_match():
    assert validation.front_equals_back({"Front": "X", "Back": "X"}, "Front", "Back") is not None

def test_front_equals_back_ignores_different_text():
    assert validation.front_equals_back({"Front": "X", "Back": "Y"}, "Front", "Back") is None

def test_find_near_duplicates_above_threshold():
    existing = [{"noteId": 1, "text": "O que e TCP"}]
    result = validation.find_near_duplicates("O que e TCP?", existing, threshold=0.85)
    assert result[0]["noteId"] == 1

def test_find_near_duplicates_below_threshold_excluded():
    existing = [{"noteId": 1, "text": "completely unrelated content"}]
    assert validation.find_near_duplicates("O que e TCP?", existing) == []

def test_missing_field_warning_flags_empty():
    assert validation.missing_field_warning({"Fonte": "  "}, "Fonte") is not None

def test_missing_field_warning_ignores_present():
    assert validation.missing_field_warning({"Fonte": "Lei 8112"}, "Fonte") is None
```

- [ ] **Step 2: Run `pytest tests/test_validation.py -v`, expect FAIL**

- [ ] **Step 3: Implement `tools/validation.py`** (pure stdlib, `difflib`
  for the ratio check; no `mw` import in this file)

- [ ] **Step 4: Run `pytest tests/test_validation.py -v`, expect PASS**

- [ ] **Step 5: Write failing tests for dry_run in `tests/test_notes.py`**

```python
def test_create_notes_dry_run_does_not_write(col):
    col.models.by_name.return_value = {"name": "Basic"}
    col.find_notes.return_value = []

    result = create_notes(
        [{"noteType": "Basic", "deck": "Default", "front": "F", "back": "B"}],
        dry_run=True,
    )

    col.add_note.assert_not_called()
    assert result["created"][0]["fields"] == {"Front": "F", "Back": "B"}
    assert "noteId" not in result["created"][0]

def test_create_notes_dry_run_warns_on_front_equals_back(col):
    col.models.by_name.return_value = {"name": "Basic"}
    col.find_notes.return_value = []

    result = create_notes(
        [{"noteType": "Basic", "deck": "Default", "front": "X", "back": "X"}],
        dry_run=True,
    )

    assert any("Front" in w or "Back" in w for w in result["created"][0]["warnings"])

def test_update_note_dry_run_does_not_write(col):
    fake_note = MagicMock()
    fake_note.items.return_value = [("Front", "old")]
    col.get_note.return_value = fake_note

    result = update_note(101, {"Front": "new"}, dry_run=True)

    col.update_note.assert_not_called()
    assert result["fields"]["Front"] == "new"

def test_update_note_dry_run_excludes_self_from_duplicate_scan(col):
    fake_note = MagicMock()
    fake_note.items.return_value = [("Front", "X"), ("Back", "Y")]
    col.get_note.return_value = fake_note
    col.find_notes.return_value = [101]

    result = update_note(101, {"Front": "X"}, dry_run=True)

    assert result["warnings"] == [] or all("duplicate" not in w.lower() for w in result["warnings"])
```

- [ ] **Step 6: Run `pytest tests/test_notes.py -v`, expect FAIL on the four
  new tests**

- [ ] **Step 7: Implement `dry_run` branch in `create_notes` and `update_note`**

Both build the warnings list from the three `validation` functions (model's
primary field pair for front/back-equals check: `("Front","Back")` for
Basic, skip that check for Cloze; near-dup scan over same-deck+same-model
notes; no `missing_field_warning` call yet — Task 3 doesn't have a
configured required field, leave the function available for later use, or
call it with a hardcoded `"Fonte"` check only if that field
exists on the note — **builder's call**: simplest correct behavior is to
skip the missing-field check when the model has no such field, so it never
false-positives on Basic/Cloze).

- [ ] **Step 8: Run `pytest tests/test_notes.py -v`, expect PASS**

- [ ] **Step 9: Update `__init__.py` schemas** — add
  `"dryRun": {"type": "boolean", "default": False}` to `create_notes` and
  `update_note` input schemas, pass `a.get("dryRun", False)` as `dry_run`.
  Also prepend this generic, domain-agnostic quality guidance to both
  tools' `description` strings (grounded in Wozniak's minimal-information
  principle, Roediger & Karpicke's testing effect, and Bjork's desirable
  difficulty — not Transpetro-specific, since any MCP client may call these
  tools without the user's own `transpetro-anki-cards` skill loaded):
  "For good recall, keep one isolated fact per card (split compound facts
  into separate notes), phrase the front as a question that forces active
  recall rather than recognition, and avoid cramming a list of 4+ items
  into a single card (one card per item, plus an optional recall-all card)."

  Also restore (with one fix) the field-format note from the reverted
  commit `115cbfc` — verified against Anki's manual and a live test deck,
  covering HTML/SVG/MathJax support, which is a real capability gap in the
  current docs (fields silently already accept this, nothing announces
  it):
  ```python
  _FIELD_FORMAT_NOTE = (
      "Fields are HTML, rendered as-is in Anki's Chromium-based webview (not sanitized "
      "by this add-on — raw HTML in, raw HTML out). Supported inline: `<b>`/`<i>`/`<span "
      "style=...>` etc, `<img src=\"file.ext\">` for images already in collection.media "
      "(jpg/png/gif/svg/webp all render), inline `<svg>...</svg>`, `[sound:file.mp3]` for "
      "audio/video (mp3/mp4 most portable; see add_media), and MathJax for math — inline "
      "`\\(x^2\\)`, block `\\[x^2\\]` (no LaTeX install needed; legacy `[latex]...[/latex]` "
      "tags need Anki's optional LaTeX renderer and are not recommended)."
  )
  ```
  The fix vs. the reverted version: `see add_audio` → `see add_media`, since
  `add_audio` was removed and Task 4 names the replacement `add_media`.
  Prepend this (and the quality-guidance line above) to both tools'
  `description` strings.

- [ ] **Step 9b: Run full `pytest`, expect PASS** (description text changes
  don't need their own test — no behavior to assert — but running the
  suite confirms the edit didn't break schema registration)

- [ ] **Step 10: Run full `pytest`, expect PASS**

- [ ] **Step 11: Commit**

```bash
git add tools/validation.py tools/notes.py tests/test_validation.py tests/test_notes.py __init__.py
git commit -m "feat: add dry_run preview with dup/sanity warnings to create_notes and update_note"
```

---

### Task 4: media attach tool

**Files:**
- Create: `tools/media.py`
- Test: `tests/test_media.py`
- Modify: `__init__.py` (register, import `tools.media as _media`)
- Modify: `scripts/build_ankiaddon.py` (add `tools/media.py`)

**Interfaces:**
- Produces: `media.add_media(note_id: int, field: str, filename: str, data_base64: str) -> dict`
  returning `{"storedFilename": str, "fields": dict}` (the note's full
  current fields after the tag was appended, for immediate verification —
  reuse `tools.notes._note_to_dict`'s fields extraction, or just
  `dict(note.items())` directly to avoid a cross-module dependency on a
  private helper — **builder's call**, prefer `dict(note.items())` inline
  since this file has no other reason to import `notes.py`).
- Extension allow-lists, matching what Anki itself supports
  (docs.ankiweb.net/media.html) rather than an arbitrary subset:
  `IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".gif", ".svg", ".webp", ".ico", ".bmp"}`
  `AV_EXTS = {".mp3", ".ogg", ".wav", ".flac", ".m4a", ".3gp", ".spx", ".oga", ".webm", ".avi", ".mov", ".mp4", ".mpg", ".mpeg", ".mkv"}`
  Image extensions append `' <img src="{stored}">'`; AV extensions append
  `" [sound:{stored}]"`. An extension in neither set raises `ValueError`
  naming both lists (e.g. `f"Unsupported file extension '{ext}'. Anki
  accepts images ({sorted(IMAGE_EXTS)}) or audio/video ({sorted(AV_EXTS)})."`) —
  do this check before writing any bytes. Raise `ValueError` for an unknown
  field name too, same style as `update_note`.

- [ ] **Step 1: Write failing tests**

```python
def test_add_media_image_appends_img_tag(col):
    fake_note = MagicMock()
    fake_note.keys.return_value = ["Front", "Back"]
    fake_note.__getitem__.return_value = "existing"
    fake_note.items.return_value = [("Front", "existing"), ("Back", "")]
    col.get_note.return_value = fake_note
    col.media.write_data.return_value = "diagram.svg"

    result = add_media(101, "Front", "diagram.svg", "PHN2Zz48L3N2Zz4=")

    col.media.write_data.assert_called_once_with("diagram.svg", b"<svg></svg>")
    fake_note.__setitem__.assert_any_call("Front", 'existing <img src="diagram.svg">')
    assert result["storedFilename"] == "diagram.svg"

def test_add_media_audio_appends_sound_tag(col):
    fake_note = MagicMock()
    fake_note.keys.return_value = ["Front", "Back"]
    fake_note.__getitem__.return_value = ""
    fake_note.items.return_value = [("Front", ""), ("Back", "")]
    col.get_note.return_value = fake_note
    col.media.write_data.return_value = "word.mp3"

    add_media(101, "Back", "word.mp3", "AAA=")

    fake_note.__setitem__.assert_any_call("Back", " [sound:word.mp3]")

def test_add_media_raises_on_unknown_field(col):
    fake_note = MagicMock()
    fake_note.keys.return_value = ["Front", "Back"]
    col.get_note.return_value = fake_note

    with pytest.raises(ValueError, match="not found"):
        add_media(101, "Nope", "x.png", "AAA=")
```

- [ ] **Step 2: Run `pytest tests/test_media.py -v`, expect FAIL**

- [ ] **Step 3: Implement `tools/media.py`**

`base64.b64decode(data_base64)` → `mw.col.media.write_data(filename, data)`
→ pick tag by `Path(filename).suffix.lower()` in `{".mp3", ".ogg", ".wav"}`
→ `note[field] = note[field] + tag` → `mw.col.update_note(note)` → return.

- [ ] **Step 4: Run `pytest tests/test_media.py -v`, expect PASS**

- [ ] **Step 5: Register tool `add_media` in `__init__.py`**

Description must state: image/audio bytes are supplied by the caller
(base64) — the add-on does not generate audio or fetch URLs — and that
`style="max-width:300px"` (or similar inline CSS) should be included by the
caller in the field HTML for a fixed small size, per the spec's SVG-sizing
requirement. Schema: `noteId` (integer), `field` (string), `filename`
(string), `dataBase64` (string), all required.

- [ ] **Step 6: Add `tools/media.py` to `scripts/build_ankiaddon.py` FILES**

- [ ] **Step 7: Run full `pytest`, expect PASS**

- [ ] **Step 8: Commit**

```bash
git add tools/media.py tests/test_media.py __init__.py scripts/build_ankiaddon.py
git commit -m "feat: add add_media tool for attaching caller-supplied image/audio bytes"
```

---

### Task 5: batch find/replace

**Files:**
- Modify: `tools/notes.py` (add `batch_update_fields`)
- Modify: `tests/test_notes.py`
- Modify: `__init__.py` (register)

**Interfaces:**
- Consumes: `_note_to_dict` (Task 2).
- Produces: `batch_update_fields(query: str, field: str, find: str, replace: str, is_regex: bool = False, dry_run: bool = True) -> dict`
  returning `{"matched": int, "changed": [{"noteId": int, "before": str, "after": str}, ...], "errors": [...]}`.
  Only notes where `field` exists and `find` actually matches are included
  in `changed`; notes without that field or without a match are skipped
  silently (not an error). Raises `ValueError` if `find` is empty/whitespace-only
  (Review Focus item). When `dry_run=False`, calls `mw.col.update_note` for
  each changed note; when `True` (the default — batch edit is destructive
  across many notes, so default to safe), writes nothing.

- [ ] **Step 1: Write failing tests**

```python
def test_batch_update_fields_dry_run_previews_without_writing(col):
    n1 = _make_note(1, fields={"Front": "foo bar"})
    col.find_notes.return_value = [1]
    col.get_note.return_value = n1

    result = batch_update_fields("deck:Default", "Front", "foo", "baz")

    assert result["changed"] == [{"noteId": 1, "before": "foo bar", "after": "baz bar"}]
    col.update_note.assert_not_called()

def test_batch_update_fields_writes_when_dry_run_false(col):
    n1 = _make_note(1, fields={"Front": "foo bar"})
    col.find_notes.return_value = [1]
    col.get_note.return_value = n1

    batch_update_fields("deck:Default", "Front", "foo", "baz", dry_run=False)

    col.update_note.assert_called_once_with(n1)
    n1.__setitem__.assert_any_call("Front", "baz bar")

def test_batch_update_fields_skips_notes_without_match(col):
    n1 = _make_note(1, fields={"Front": "no match here"})
    col.find_notes.return_value = [1]
    col.get_note.return_value = n1

    result = batch_update_fields("deck:Default", "Front", "foo", "baz")

    assert result["changed"] == []

def test_batch_update_fields_supports_regex(col):
    n1 = _make_note(1, fields={"Front": "item (a) text"})
    col.find_notes.return_value = [1]
    col.get_note.return_value = n1

    result = batch_update_fields("deck:Default", "Front", r"\(([a-z])\)", r"[\1]", is_regex=True)

    assert result["changed"][0]["after"] == "item [a] text"

def test_batch_update_fields_rejects_empty_find():
    with pytest.raises(ValueError, match="find"):
        batch_update_fields("deck:Default", "Front", "", "x")
```

- [ ] **Step 2: Run `pytest tests/test_notes.py -v`, expect FAIL**

- [ ] **Step 3: Implement `batch_update_fields`** — `re.sub` when
  `is_regex`, else plain `str.replace`; iterate `mw.col.find_notes(query)`.

- [ ] **Step 4: Run `pytest tests/test_notes.py -v`, expect PASS**

- [ ] **Step 5: Register tool `batch_update_fields` in `__init__.py`**

Description: find/replace (plain text or regex) across one field of every
note matching an Anki search query. Defaults to preview-only
(`dryRun: true`); call again with `dryRun: false` to apply. Schema fields:
`query`, `field`, `find`, `replace` (all string, required), `isRegex`
(boolean, default false), `dryRun` (boolean, default true).

- [ ] **Step 6: Run full `pytest`, expect PASS**

- [ ] **Step 7: Commit**

```bash
git add tools/notes.py tests/test_notes.py __init__.py
git commit -m "feat: add batch_update_fields tool for find/replace across matched notes"
```

---

### Task 6: insights extension (tag filter, leeches, forecast)

**Files:**
- Modify: `tools/insights.py`
- Modify: `tests/test_insights.py`
- Modify: `__init__.py` (schema: add `tag`, `days` params)

**Interfaces:**
- `get_insights(deck: str = None, tag: str = None, days: int = 30) -> dict` —
  adds to the existing return dict:
  - `"suspendedCount"` — cards with `queue == -1` (any suspend reason,
    manual or leech).
  - `"leechCount"` — suspended cards whose note also carries Anki's
    built-in `leech` tag (`mw.col.find_notes(f"{tag_clause} tag:leech")`),
    i.e. the subset of `suspendedCount` that Anki itself flagged, not just
    any manual suspend.
  - `"lapseCount"` — revlog rows with `ease == 1` ("Again") in the `days`
    window, same `card_clause`/`cutoff` filtering already used for
    `retentionRate` (a lapse = a card that regressed/was forgotten).
  - `"avgTimePerCardMs"` (from `revlog.time`, same `card_clause`/`cutoff`
    filtering already used for `retentionRate`).
  - `"reviewForecast"` — list of `{"date": "YYYY-MM-DD", "count": int}` for
    the next 7 days, computed from `cards.due` (day-based, relative to
    `mw.col.sched.today`) for `queue IN (1,2,3)`.
  `tag` filtering uses `mw.col.find_notes(f"tag:{tag}")` intersected with
  the deck-filtered card ids (reuse the existing `deck` branch's note-id
  approach — when both `deck` and `tag` given, the note-id set is the
  intersection of the two searches; when only `tag` given, build
  `card_clause`/`plain_clause` from that note's card ids via
  `"c.nid IN (...)"` rather than the current `"c.did = ?"`, since tag
  filtering is a note-level, not deck-level, condition).

- [ ] **Step 1: Write failing tests**

```python
def test_includes_leech_count(col):
    col.decks.id.return_value = None
    col.db.all.side_effect = _insights_rows(leech_count=3)
    ...
    result = get_insights()
    assert result["leechCount"] == 3

def test_filters_by_tag(col):
    col.find_notes.return_value = [1, 2]
    ...
    result = get_insights(tag="direito")
    col.find_notes.assert_any_call("tag:direito")

def test_review_forecast_has_seven_days(col):
    ...
    result = get_insights()
    assert len(result["reviewForecast"]) == 7
    assert all({"date", "count"} <= r.keys() for r in result["reviewForecast"])
```

Exact mock plumbing for `col.db.all.side_effect` is the implementer's call —
follow the existing `test_insights.py` conventions for sequencing multiple
`db.all` calls (the function already makes several; add one more
leech-count query and one forecast query, in a fixed, documented order so
tests can target them by call index or by matching on the SQL fragment).

- [ ] **Step 2: Run `pytest tests/test_insights.py -v`, expect FAIL**

- [ ] **Step 3: Implement the extension in `tools/insights.py`**

Add the tag-intersection branch, the leech `_scalar` query
(`queue=-1`), avg time query (`SELECT avg(time) FROM revlog ...` same
clause/cutoff as `reviews_count`), and the 7-day forecast loop computing
`due = today + offset` per day, one `_scalar` call per day (0..6).

- [ ] **Step 4: Run `pytest tests/test_insights.py -v`, expect PASS**

- [ ] **Step 5: Update `__init__.py`'s `get_insights` schema** — add `tag`
  (string) and `days` (integer, default 30) properties, pass through.

- [ ] **Step 6: Run full `pytest`, expect PASS**

- [ ] **Step 7: Commit**

```bash
git add tools/insights.py tests/test_insights.py __init__.py
git commit -m "feat: extend get_insights with tag filter, leech count, and review forecast"
```

---

### Task 7: note type tools (list/create/diagnose)

**Files:**
- Create: `tools/notetypes.py`
- Test: `tests/test_notetypes.py`
- Modify: `__init__.py` (register three tools, import `tools.notetypes as _notetypes`)
- Modify: `scripts/build_ankiaddon.py` (add `tools/notetypes.py`)

**Interfaces:**
- `notetypes.list_note_types() -> dict` → `{"noteTypes": [{"name": str, "fields": [str, ...]}]}`,
  from `mw.col.models.all_names_and_ids()` + `mw.col.models.by_name(name)["flds"]`.
- `notetypes.get_note_type_info(name: str) -> dict` → `{"name": str, "fields": [str, ...], "templates": [{"name": str, "qfmt": str, "afmt": str}, ...], "css": str}`.
  Raises `ValueError` if the model doesn't exist. This is the Cloze
  diagnostic: caller compares the dumped `fields`/`templates` against a
  known-good Cloze definition to spot what's missing/renamed.
- `notetypes.create_note_type(name: str, fields: list[str], css: str = "") -> dict` →
  `{"name": str, "fields": list[str]}`. Raises `ValueError` if a model
  named `name` already exists (Review Focus item). Uses
  `mw.col.models.new(name)`, `mw.col.models.new_field(f)` +
  `mw.col.models.add_field(model, field)` per field, one basic template
  (front = first field, back = first field + hr + second field, if present)
  via `mw.col.models.new_template("Card 1")`, sets `css` if given, then
  `mw.col.models.add_dict(model)`.

- [ ] **Step 1: Write failing tests**

```python
def test_list_note_types(col):
    col.models.all_names_and_ids.return_value = [MagicMock(name="Basic"), MagicMock(name="Cloze")]
    col.models.by_name.side_effect = lambda n: {"flds": [{"name": "Front"}, {"name": "Back"}]}
    result = list_note_types()
    assert result["noteTypes"][0]["name"] == "Basic"

def test_get_note_type_info_raises_when_missing(col):
    col.models.by_name.return_value = None
    with pytest.raises(ValueError, match="not found"):
        get_note_type_info("Nope")

def test_create_note_type_raises_when_name_exists(col):
    col.models.by_name.return_value = {"name": "MyType"}
    with pytest.raises(ValueError, match="already exists"):
        create_note_type("MyType", ["Front", "Back"])

def test_create_note_type_builds_fields_and_adds_model(col):
    col.models.by_name.return_value = None
    fake_model = {"flds": [], "tmpls": []}
    col.models.new.return_value = fake_model
    col.models.new_field.side_effect = lambda n: {"name": n}
    col.models.new_template.return_value = {"name": "Card 1"}

    create_note_type("Concurso", ["Front", "Back", "Fonte"])

    assert col.models.add_field.call_count == 3
    col.models.add_dict.assert_called_once_with(fake_model)
```

- [ ] **Step 2: Run `pytest tests/test_notetypes.py -v`, expect FAIL**

- [ ] **Step 3: Implement `tools/notetypes.py`**

- [ ] **Step 4: Run `pytest tests/test_notetypes.py -v`, expect PASS**

- [ ] **Step 5: Register the three tools in `__init__.py`**

`list_note_types` (empty schema), `get_note_type_info` (`name: string,
required`), `create_note_type` (`name: string`, `fields: array of string
minItems 1`, `css: string optional`, all under `required: [name, fields]`).
Description for `get_note_type_info` should explicitly say it's read-only
and meant for diagnosing a broken/unexpected model (e.g. the user's Cloze
"Back Extra" field error) by comparing against the stock definition.

- [ ] **Step 6: Add `tools/notetypes.py` to `scripts/build_ankiaddon.py` FILES**

- [ ] **Step 7: Run full `pytest`, expect PASS**

- [ ] **Step 8: Commit**

```bash
git add tools/notetypes.py tests/test_notetypes.py __init__.py scripts/build_ankiaddon.py
git commit -m "feat: add note type list/create/diagnose tools"
```

---

### Task 8: README/AnkiWeb description update

**Files:**
- Modify: `README.md` (tool list, confirm whichever file documents the MCP
  tool surface — follow existing doc style/location for prior tools, per
  CLAUDE.md there is no separate doc file named beyond README; grep for
  where `create_notes` is already documented and mirror that section for
  each new tool)

**Interfaces:** none (docs only).

- [ ] **Step 1: Locate existing tool documentation**

Run: `grep -rn "create_notes" README.md *.md 2>/dev/null` (or wherever the
existing docs live) to find the section listing tools.

- [ ] **Step 2: Add one entry per new/changed tool**

`undo_last_operation`, `add_media`, `batch_update_fields`,
`list_note_types`, `get_note_type_info`, `create_note_type`, plus a note
that `create_notes`/`update_note` now support `dryRun` and return full note
content. Mirror the existing entries' format exactly (same style used for
`create_notes` etc.).

- [ ] **Step 3: Commit**

```bash
git add README.md
git commit -m "docs: document the new MCP tools and dry_run/return-content changes"
```

---

## Self-Review Notes

- **Spec coverage:** every spec goal (1 return-content, 2 dry_run, 3 media,
  4 batch find/replace, 5 insights, 6 note types, 7 undo) maps to a task
  above (Tasks 2, 3, 4, 5, 6, 7, 1 respectively). The spec's noteId-stability
  goal needed no task (already satisfied, confirmed to user in conversation).
  Real semantic dup detection and in-addon TTS are explicitly out of scope
  and excluded.
- **Review Focus** items each have an owning test: empty-`find` rejection
  (Task 5, step 1's last test), dry_run-never-writes (Task 3, steps 1 and 5
  assert `add_note`/`update_note` not called), self-exclusion from dup scan
  (Task 3, `test_update_note_dry_run_excludes_self_from_duplicate_scan`),
  nothing-to-undo (Task 1, `test_reports_nothing_to_undo`), duplicate model
  name on create (Task 7, `test_create_note_type_raises_when_name_exists`).
- **Type consistency:** `_note_to_dict` (Task 2) is reused by Task 4's
  description discussion (explicitly decided against importing it, to avoid
  coupling `media.py` to `notes.py`) and is the shape every other task's
  "returns the note" language refers back to.
- Build order matches the spec: 1 (undo) → 2 (return content) → 3 (dry_run,
  depends on 2's `_note_to_dict`-adjacent shape) → 4 (media) → 5 (batch
  edit) → 6 (insights) → 7 (note types, most speculative) → 8 (docs last).
