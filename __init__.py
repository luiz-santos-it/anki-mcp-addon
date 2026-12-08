try:
    from aqt import gui_hooks, mw
    from aqt.utils import showWarning
    _IN_ANKI = True
except ImportError:
    _IN_ANKI = False

if _IN_ANKI:
    from . import config_ui, protocol, server
    from .tools import decks as _decks
    from .tools import insights as _insights
    from .tools import media as _media
    from .tools import notes as _notes
    from .tools import notetypes as _notetypes
    from .tools import ops as _ops
    from .tools import study as _study
    from .tools import sync as _sync
    from .tools import tags as _tags


_QUALITY_GUIDANCE = (
    "For good recall, keep one isolated fact per card (split compound facts "
    "into separate notes), phrase the front as a question that forces active "
    "recall rather than recognition, and avoid cramming a list of 4+ items "
    "into a single card (one card per item, plus an optional recall-all card). "
)

_FIELD_FORMAT_NOTE = (
    "Fields are HTML, rendered as-is in Anki's Chromium-based webview (not sanitized "
    "by this add-on — raw HTML in, raw HTML out). Supported inline: `<b>`/`<i>`/`<span "
    "style=...>` etc, `<img src=\"file.ext\">` for images already in collection.media "
    "(jpg/png/gif/svg/webp all render), inline `<svg>...</svg>`, `[sound:file.mp3]` for "
    "audio/video (mp3/mp4 most portable; see add_media), and MathJax for math — inline "
    "`\\(x^2\\)`, block `\\[x^2\\]` (no LaTeX install needed; legacy `[latex]...[/latex]` "
    "tags need Anki's optional LaTeX renderer and are not recommended). "
)


def _register_tools():
    p = protocol

    p.register_tool(
        "create_notes",
        _QUALITY_GUIDANCE + _FIELD_FORMAT_NOTE
        + " Create Basic or Cloze notes. Supports batch creation.",
        {
            "type": "object",
            "properties": {
                "notes": {
                    "type": "array",
                    "minItems": 1,
                    "items": {
                        "type": "object",
                        "properties": {
                            "noteType": {"type": "string", "enum": ["Basic", "Cloze"]},
                            "deck": {"type": "string"},
                            "front": {"type": "string"},
                            "back": {"type": "string"},
                            "text": {"type": "string"},
                            "backExtra": {"type": "string"},
                            "tags": {"type": "array", "items": {"type": "string"}},
                        },
                        "required": ["noteType", "deck"],
                    },
                },
                "dryRun": {
                    "type": "boolean",
                    "default": False,
                    "description": "Preview creation without writing to the collection: "
                    "returns fields and dup/sanity warnings instead of saved notes.",
                },
            },
            "required": ["notes"],
        },
        lambda a: _notes.create_notes(a["notes"], a.get("dryRun", False)),
    )

    p.register_tool(
        "search_notes",
        "Search notes with Anki browser syntax. Returns up to `limit` notes (default 50). "
        "Field search: `Front:*keyword*`. Tag search: `tag:foo`. Deck: `deck:\"Name\"`.",
        {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "limit": {"type": "integer", "default": 50, "minimum": 1, "maximum": 500},
                "offset": {"type": "integer", "default": 0, "minimum": 0},
            },
            "required": ["query"],
        },
        lambda a: _notes.search_notes(a["query"], a.get("limit", 50), a.get("offset", 0)),
    )

    p.register_tool(
        "update_note",
        _QUALITY_GUIDANCE + _FIELD_FORMAT_NOTE
        + " Edit note fields in place by note ID. Preserves all card scheduling data. "
        "Returns the saved note.",
        {
            "type": "object",
            "properties": {
                "noteId": {"type": "integer"},
                "fields": {
                    "type": "object",
                    "description": "Field name → new value. Must supply at least one field.",
                    "additionalProperties": {"type": "string"},
                },
                "dryRun": {
                    "type": "boolean",
                    "default": False,
                    "description": "Preview the edit without writing to the collection: "
                    "returns the merged fields and dup/sanity warnings instead of saving.",
                },
            },
            "required": ["noteId", "fields"],
        },
        lambda a: _notes.update_note(a["noteId"], a["fields"], a.get("dryRun", False)),
    )

    p.register_tool(
        "add_tags",
        "Add tags to notes, either by note ID or by an Anki search query (exactly "
        "one of noteIds/query). Use '::' for hierarchy (e.g. 'subject::topic'). "
        "Tags must not contain spaces.",
        {
            "type": "object",
            "properties": {
                "noteIds": {"type": "array", "items": {"type": "integer"}, "minItems": 1},
                "query": {"type": "string"},
                "tags": {"type": "array", "items": {"type": "string"}, "minItems": 1},
            },
            "required": ["tags"],
        },
        lambda a: _notes.add_tags(a.get("noteIds"), a["tags"], a.get("query")),
    )

    p.register_tool(
        "remove_tags",
        "Remove tags from notes, either by note ID or by an Anki search query "
        "(exactly one of noteIds/query).",
        {
            "type": "object",
            "properties": {
                "noteIds": {"type": "array", "items": {"type": "integer"}, "minItems": 1},
                "query": {"type": "string"},
                "tags": {"type": "array", "items": {"type": "string"}, "minItems": 1},
            },
            "required": ["tags"],
        },
        lambda a: _notes.remove_tags(a.get("noteIds"), a["tags"], a.get("query")),
    )

    p.register_tool(
        "list_tags",
        "List every tag currently in use, sorted alphabetically.",
        {"type": "object", "properties": {}},
        lambda a: _tags.list_tags(),
    )

    p.register_tool(
        "rename_tag",
        "Rename a tag everywhere it's used, including as a prefix on hierarchical "
        "children (e.g. renaming 'redes' also renames 'redes::ospf'). Returns how "
        "many notes were touched.",
        {
            "type": "object",
            "properties": {
                "oldName": {"type": "string"},
                "newName": {"type": "string"},
            },
            "required": ["oldName", "newName"],
        },
        lambda a: _tags.rename_tag(a["oldName"], a["newName"]),
    )

    p.register_tool(
        "delete_notes",
        "Delete notes by ID. Also deletes all associated cards. For a large or "
        "irreversible-feeling batch, call create_restore_point first. Pass dryRun: "
        "true to preview the full content of what would be deleted without deleting.",
        {
            "type": "object",
            "properties": {
                "noteIds": {"type": "array", "items": {"type": "integer"}, "minItems": 1},
                "dryRun": {"type": "boolean", "default": False},
            },
            "required": ["noteIds"],
        },
        lambda a: _notes.delete_notes(a["noteIds"], a.get("dryRun", False)),
    )

    p.register_tool(
        "move_notes",
        "Move notes to another deck. Resolves note IDs to card IDs internally; "
        "preserves all scheduling (interval, ease, review history). Always a single "
        "undo step regardless of batch size, so undo_last_operation reverts the "
        "whole move. The source deck is never deleted, even if it ends up empty; "
        "use delete_decks for that separately.",
        {
            "type": "object",
            "properties": {
                "noteIds": {"type": "array", "items": {"type": "integer"}, "minItems": 1},
                "deck": {"type": "string", "description": "Target deck name. Created if it does not exist."},
            },
            "required": ["noteIds", "deck"],
        },
        lambda a: _notes.move_notes(a["noteIds"], a["deck"]),
    )

    p.register_tool(
        "batch_update_fields",
        "Find/replace (plain text or regex) across one field of every note matching an "
        "Anki search query. Defaults to preview-only (dryRun: true); call again with "
        "dryRun: false to apply. For a large match set, call create_restore_point first. "
        "The response is always compact: `changedCount` is the true total, but the "
        "`changed` before/after list is capped at `limit` (default 20) examples; check "
        "`truncated` to see if more were cut. Narrow `query` by deck/tag for a smaller, "
        "fully-inspectable preview instead of raising `limit` on a huge match set.",
        {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "field": {"type": "string"},
                "find": {"type": "string"},
                "replace": {"type": "string"},
                "isRegex": {"type": "boolean", "default": False},
                "dryRun": {"type": "boolean", "default": True},
                "limit": {
                    "type": "integer",
                    "default": 20,
                    "description": "Max before/after examples to return in `changed`. "
                    "Does not affect how many notes are matched or written.",
                },
            },
            "required": ["query", "field", "find", "replace"],
        },
        lambda a: _notes.batch_update_fields(
            a["query"], a["field"], a["find"], a["replace"],
            a.get("isRegex", False), a.get("dryRun", True), a.get("limit", 20),
        ),
    )

    p.register_tool(
        "create_deck",
        "Create a deck or subdeck. Use '::' for hierarchy, e.g. 'Parent::Child'.",
        {
            "type": "object",
            "properties": {"name": {"type": "string"}},
            "required": ["name"],
        },
        lambda a: _decks.create_deck(a["name"]),
    )

    p.register_tool(
        "list_decks",
        "List all decks with due/new/learn counts.",
        {"type": "object", "properties": {}},
        lambda a: _decks.list_decks(),
    )

    p.register_tool(
        "rename_deck",
        "Rename a deck. Renaming a parent also renames its subdecks' shared prefix "
        "(e.g. 'Parent::Child' stays nested under the new name). Fails if the new "
        "name is already taken.",
        {
            "type": "object",
            "properties": {
                "deck": {"type": "string"},
                "newName": {"type": "string"},
            },
            "required": ["deck", "newName"],
        },
        lambda a: _decks.rename_deck(a["deck"], a["newName"]),
    )

    p.register_tool(
        "delete_decks",
        "Delete decks by name. Also removes all cards inside them. For a deck with many "
        "cards, call create_restore_point first.",
        {
            "type": "object",
            "properties": {
                "deckNames": {"type": "array", "items": {"type": "string"}, "minItems": 1},
            },
            "required": ["deckNames"],
        },
        lambda a: _decks.delete_decks(a["deckNames"]),
    )

    p.register_tool(
        "get_due_cards",
        "Get cards due for review. Returns up to `limit` cards (default 20, max 100). "
        "Omit deck to get due cards across all decks.",
        {
            "type": "object",
            "properties": {
                "deck": {"type": "string"},
                "limit": {"type": "integer", "default": 20, "minimum": 1, "maximum": 100},
            },
        },
        lambda a: _study.get_due_cards(a.get("deck", ""), a.get("limit", 20)),
    )

    p.register_tool(
        "submit_answer",
        "Record answer for a due card. 1=Again, 2=Hard, 3=Good, 4=Easy. "
        "Call get_due_cards before submit_answer.",
        {
            "type": "object",
            "properties": {
                "cardId": {"type": "integer"},
                "ease": {"type": "integer", "enum": [1, 2, 3, 4]},
            },
            "required": ["cardId", "ease"],
        },
        lambda a: _study.submit_answer(a["cardId"], a["ease"]),
    )

    p.register_tool(
        "reschedule_cards",
        "Postpone cards by N days. days=0 = due today.",
        {
            "type": "object",
            "properties": {
                "cardIds": {"type": "array", "items": {"type": "integer"}, "minItems": 1},
                "days": {"type": "integer", "minimum": 0},
            },
            "required": ["cardIds", "days"],
        },
        lambda a: _study.reschedule_cards(a["cardIds"], a["days"]),
    )

    p.register_tool(
        "suspend_cards",
        "Suspend or unsuspend cards, either by card ID or by an Anki search query "
        "(exactly one of cardIds/query, e.g. query: 'tag:leech'). Suspended cards "
        "are hidden from scheduling indefinitely but not deleted.",
        {
            "type": "object",
            "properties": {
                "cardIds": {"type": "array", "items": {"type": "integer"}, "minItems": 1},
                "query": {"type": "string"},
                "suspend": {"type": "boolean", "description": "true = suspend, false = unsuspend"},
            },
            "required": ["suspend"],
        },
        lambda a: _study.suspend_cards(a.get("cardIds"), a["suspend"], a.get("query")),
    )

    p.register_tool(
        "forget_cards",
        "Reset cards to new state. Wipes scheduling data but preserves note content and tags.",
        {
            "type": "object",
            "properties": {
                "cardIds": {"type": "array", "items": {"type": "integer"}, "minItems": 1},
            },
            "required": ["cardIds"],
        },
        lambda a: _study.forget_cards(a["cardIds"]),
    )

    p.register_tool(
        "create_filtered_deck",
        "Create a filtered (cram) study deck that pulls in cards matching an Anki "
        "search query, e.g. 'tag:transpetro tag:erro-prova', for focused review "
        "ahead of an exam. Anki excludes cards that are suspended, buried, or "
        "already in another filtered deck. `reschedule` (default true) means normal "
        "answers here affect the card's real-world scheduling; set false for a "
        "study pass that doesn't touch it.",
        {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "search": {"type": "string"},
                "limit": {"type": "integer", "default": 100},
                "reschedule": {"type": "boolean", "default": True},
            },
            "required": ["name", "search"],
        },
        lambda a: _study.create_filtered_deck(
            a["name"], a["search"], a.get("limit", 100), a.get("reschedule", True)
        ),
    )

    p.register_tool(
        "get_insights",
        "Retention stats: retention rate, overdue/suspended/leech/lapse counts, average "
        "interval, average time per card, and a 7-day review forecast. Omit deck/tag for "
        "collection-wide stats; filter by deck, by tag, or both (intersected). "
        "`days` (default 30) controls the lookback window for retention/lapse/avg-time stats.",
        {
            "type": "object",
            "properties": {
                "deck": {"type": "string"},
                "tag": {"type": "string"},
                "days": {"type": "integer"},
            },
        },
        lambda a: _insights.get_insights(a.get("deck"), a.get("tag"), a.get("days", 30)),
    )

    p.register_tool(
        "get_card_history",
        "Full review history for one card: every revlog entry (timestamp, ease, "
        "resulting interval, time spent) in chronological order. Use this to "
        "investigate a specific leech instead of just its count.",
        {
            "type": "object",
            "properties": {"cardId": {"type": "integer"}},
            "required": ["cardId"],
        },
        lambda a: _insights.get_card_history(a["cardId"]),
    )

    p.register_tool(
        "sync",
        "Trigger AnkiWeb sync.",
        {"type": "object", "properties": {}},
        lambda a: _sync.sync(),
    )

    p.register_tool(
        "add_media",
        "Attach an image or audio/video file to a note field. The caller supplies the "
        "file bytes as base64 (dataBase64) — this add-on only stores what it's given; it "
        "does not generate audio or image content itself (no TTS, no image generation) "
        "and does not fetch URLs, so the caller must provide "
        "already-encoded media content. Appends `<img src=\"...\">` for image extensions or "
        "`[sound:...]` for audio/video extensions to the given field. For an inline SVG or "
        "any image that should render at a fixed small size, include inline CSS in the field "
        "HTML yourself, e.g. `style=\"max-width:300px\"` on the `<img>` tag.",
        {
            "type": "object",
            "properties": {
                "noteId": {"type": "integer"},
                "field": {"type": "string"},
                "filename": {
                    "type": "string",
                    "description": "Filename with extension, used to pick image vs audio/video "
                    "tag and to store in collection.media.",
                },
                "dataBase64": {"type": "string", "description": "File content, base64-encoded."},
            },
            "required": ["noteId", "field", "filename", "dataBase64"],
        },
        lambda a: _media.add_media(a["noteId"], a["field"], a["filename"], a["dataBase64"]),
    )

    p.register_tool(
        "create_image_occlusion_note",
        "Create an Image Occlusion note: an image with one or more hidden regions the "
        "learner reveals one at a time (e.g. labeling a network topology diagram). "
        "The caller supplies the image bytes as base64 and the shapes to hide — this "
        "add-on does not detect regions automatically. Each shape: `shape` (rect, "
        "ellipse, polygon, or text), `ordinals` (which card number(s) reveal it — "
        "same ordinal on multiple shapes groups them into one card), and `properties` "
        "(rect/ellipse: left/top/width/height, plus rx/ry for ellipse; polygon: "
        "points='x1,y1 x2,y2 ...'; text: text). Experimental: exercised only against "
        "mocked calls, not a live Anki profile — try it once before relying on it.",
        {
            "type": "object",
            "properties": {
                "filename": {"type": "string"},
                "dataBase64": {"type": "string"},
                "shapes": {
                    "type": "array",
                    "minItems": 1,
                    "items": {
                        "type": "object",
                        "properties": {
                            "shape": {"type": "string", "enum": ["rect", "ellipse", "polygon", "text"]},
                            "ordinals": {"type": "array", "items": {"type": "integer"}, "minItems": 1},
                            "properties": {"type": "object", "additionalProperties": {"type": "string"}},
                        },
                        "required": ["shape", "ordinals"],
                    },
                },
                "header": {"type": "string"},
                "backExtra": {"type": "string"},
                "tags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["filename", "dataBase64", "shapes"],
        },
        lambda a: _media.create_image_occlusion_note(
            a["filename"], a["dataBase64"], a["shapes"],
            a.get("header", ""), a.get("backExtra", ""), a.get("tags"),
        ),
    )

    p.register_tool(
        "list_note_types",
        "List all note types with their field names.",
        {"type": "object", "properties": {}},
        lambda a: _notetypes.list_note_types(),
    )

    p.register_tool(
        "get_note_type_info",
        "Read-only diagnostic: dumps a note type's fields, card templates (qfmt/afmt), "
        "and CSS. Use this to diagnose a broken or unexpected note type — e.g. if the "
        "stock Cloze type's 'Back Extra' field is erroring on a profile — by comparing "
        "the dumped definition against a known-good Cloze note type. Does not modify "
        "anything.",
        {
            "type": "object",
            "properties": {"name": {"type": "string"}},
            "required": ["name"],
        },
        lambda a: _notetypes.get_note_type_info(a["name"]),
    )

    p.register_tool(
        "create_note_type",
        "Create a new note type with the given fields and one basic card template "
        "(front = first field; back = first field + a horizontal rule + second field, "
        "if present). Fails if a note type with this name already exists.",
        {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "fields": {
                    "type": "array",
                    "items": {"type": "string"},
                    "minItems": 1,
                },
                "css": {"type": "string"},
            },
            "required": ["name", "fields"],
        },
        lambda a: _notetypes.create_note_type(a["name"], a["fields"], a.get("css", "")),
    )

    p.register_tool(
        "convert_note_type",
        "Convert notes to a different note type, reusing Anki's own built-in "
        "change-note-type logic (the same thing the 'Change Note Type' dialog does), "
        "not a hand-rolled migration — scheduling is preserved. Fields are mapped "
        "to the new type by matching names automatically; a new field with no "
        "matching old name comes back empty (`fromOldField: null` in the preview). "
        "All note_ids must share the same current note type. Call with dryRun: true "
        "first to inspect fieldMapping before converting for real; call "
        "create_restore_point before converting a large batch.",
        {
            "type": "object",
            "properties": {
                "noteIds": {"type": "array", "items": {"type": "integer"}, "minItems": 1},
                "newNoteType": {"type": "string"},
                "dryRun": {"type": "boolean", "default": False},
            },
            "required": ["noteIds", "newNoteType"],
        },
        lambda a: _notetypes.convert_note_type(
            a["noteIds"], a["newNoteType"], a.get("dryRun", False)
        ),
    )

    p.register_tool(
        "undo_last_operation",
        "Undo the most recent collection-changing operation(s) (note add/edit/delete, "
        "move, tag change). Pass `steps` to undo more than one in sequence (stops "
        "early if there's nothing left to undo). Returns `operations` in the order "
        "undone, and `operation` as the first one. Note: a batch operation across "
        "many notes may still be several undo steps depending on how it wrote; check "
        "each tool's own behavior.",
        {
            "type": "object",
            "properties": {
                "steps": {"type": "integer", "default": 1, "minimum": 1},
            },
        },
        lambda a: _ops.undo_last_operation(a.get("steps", 1)),
    )

    p.register_tool(
        "create_restore_point",
        "Create a full collection backup on disk now, bypassing Anki's normal backup "
        "interval. Call this before a risky bulk operation (mass delete_notes, "
        "delete_decks, or a large batch_update_fields write) so you have a point to "
        "restore from regardless of what happens afterward — unlike "
        "undo_last_operation, this survives later edits. Restoring is manual: the user "
        "picks the backup from Anki's profile screen (\"Restore from backup\"), since "
        "that requires closing the collection. `created: false` means the collection "
        "hasn't changed since the last backup, so no new one was needed.",
        {"type": "object", "properties": {}},
        lambda a: _ops.create_restore_point(),
    )


def _restart_server(port: int) -> bool:
    server.stop()
    return server.start(port)


def _warn_port_in_use(port: int) -> None:
    showWarning(
        f"anki-mcp: port {port} is already in use, so the MCP server did not "
        f"start. Change the port in Tools → Add-ons → anki-mcp → Config."
    )


def _on_profile_did_open():
    if mw.col is None:
        return
    _study.reset_queue()
    _register_tools()
    cfg = mw.addonManager.getConfig(__name__) or {}
    port = cfg.get("port", 8766)
    if not server.start(port):
        _warn_port_in_use(port)


def _open_config_dialog() -> None:
    config_ui.open_config_dialog(mw, __name__, _restart_server)


if _IN_ANKI:
    gui_hooks.profile_did_open.append(_on_profile_did_open)
    mw.addonManager.setConfigAction(__name__, _open_config_dialog)
