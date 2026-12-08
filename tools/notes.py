import re

from aqt import mw

from . import validation
from .search import quote_deck

# Primary text field used for the near-duplicate scan, per model.
_PRIMARY_FIELD = {"Basic": "Front", "Cloze": "Text"}
# Front/Back field pair to flag when identical, per model. Cloze has no
# meaningful "front equals back" check, so it's intentionally absent.
_FRONT_BACK_FIELDS = {"Basic": ("Front", "Back")}


def _note_to_dict(note) -> dict:
    return {
        "noteId": note.id,
        "modelName": note.note_type()["name"],
        "fields": dict(note.items()),
        "tags": list(note.tags),
        "cards": list(note.card_ids()),
    }


def search_notes(query: str, limit: int = 50, offset: int = 0) -> dict:
    note_ids = list(mw.col.find_notes(query))
    total = len(note_ids)
    page_ids = note_ids[offset : offset + limit]
    notes = []
    for nid in page_ids:
        note = mw.col.get_note(nid)
        notes.append(_note_to_dict(note))
    return {"total": total, "offset": offset, "notes": notes}


def _duplicate_candidates(model_name: str, deck: str | None = None, exclude_note_id: int | None = None) -> list[dict]:
    """Fetch {"noteId", "text"} entries for existing notes of `model_name`
    (optionally restricted to `deck`), using the model's primary text
    field, excluding `exclude_note_id` (the note being edited, if any)."""
    primary_field = _PRIMARY_FIELD.get(model_name)
    if primary_field is None:
        return []
    query = f"note:{model_name}" if deck is None else f"deck:{quote_deck(deck)} note:{model_name}"
    note_ids = mw.col.find_notes(query)
    candidates = []
    for nid in note_ids:
        if nid == exclude_note_id:
            continue
        note = mw.col.get_note(nid)
        text = dict(note.items()).get(primary_field, "")
        candidates.append({"noteId": nid, "text": text})
    return candidates


def _sanity_warnings(model_name: str, fields: dict) -> list:
    warnings = []
    front_back = _FRONT_BACK_FIELDS.get(model_name)
    if front_back:
        warning = validation.front_equals_back(fields, *front_back)
        if warning:
            warnings.append(warning)
    return warnings


def create_notes(notes_input: list, dry_run: bool = False) -> dict:
    created = []
    errors = []
    for i, n in enumerate(notes_input):
        label = f"Note {i + 1}"
        note_type_key = n.get("noteType", "Basic")
        deck = n.get("deck") or ""
        if not isinstance(deck, str):
            errors.append(f"{label}: deck must be a string")
            continue

        if not deck.strip():
            errors.append(f"{label}: deck is required")
            continue

        if note_type_key == "Basic":
            model_name = "Basic"
            fields = {"Front": n.get("front", ""), "Back": n.get("back", "")}
        elif note_type_key == "Cloze":
            model_name = "Cloze"
            fields = {"Text": n.get("text", ""), "Back Extra": n.get("backExtra", "")}
        else:
            errors.append(f"{label}: unknown noteType '{note_type_key}'")
            continue

        model = mw.col.models.by_name(model_name)
        if model is None:
            errors.append(f"{label}: model '{model_name}' not found in collection")
            continue

        if dry_run:
            warnings = _sanity_warnings(model_name, fields)
            primary_field = _PRIMARY_FIELD.get(model_name)
            if primary_field:
                candidates = _duplicate_candidates(model_name, deck=deck)
                dupes = validation.find_near_duplicates(fields.get(primary_field, ""), candidates)
                warnings.extend(
                    f"Possible duplicate of note {d['noteId']} (similarity {d['ratio']:.2f})"
                    for d in dupes
                )
            created.append({
                "fields": fields,
                "tags": n.get("tags", []),
                "deck": deck,
                "warnings": warnings,
            })
            continue

        deck_id = mw.col.decks.id(deck, create=True)
        note = mw.col.new_note(model)
        try:
            for fname, val in fields.items():
                note[fname] = val
            note.tags = n.get("tags", [])
            mw.col.add_note(note, deck_id)
            created.append(_note_to_dict(note))
        except Exception as e:
            errors.append(f"{label}: {e}")

    return {"created": created, "errors": errors}


def update_note(note_id: int, fields: dict, dry_run: bool = False) -> dict:
    if not fields:
        raise ValueError("At least one field must be provided")
    note = mw.col.get_note(note_id)

    if dry_run:
        current_fields = dict(note.items())
        merged_fields = {**current_fields, **fields}
        model_name = note.note_type()["name"]
        warnings = _sanity_warnings(model_name, merged_fields)
        known_fields = note.keys()
        warnings.extend(
            f"Field '{fname}' not found on note {note_id}"
            for fname in fields
            if fname not in known_fields
        )
        primary_field = _PRIMARY_FIELD.get(model_name)
        if primary_field:
            candidates = _duplicate_candidates(model_name, exclude_note_id=note_id)
            dupes = validation.find_near_duplicates(merged_fields.get(primary_field, ""), candidates)
            warnings.extend(
                f"Possible duplicate of note {d['noteId']} (similarity {d['ratio']:.2f})"
                for d in dupes
            )
        return {"noteId": note_id, "fields": merged_fields, "warnings": warnings}

    for fname, val in fields.items():
        note[fname] = val
    mw.col.update_note(note)
    return _note_to_dict(note)


def delete_notes(note_ids: list, dry_run: bool = False) -> dict:
    if dry_run:
        preview = []
        errors = []
        for nid in note_ids:
            try:
                note = mw.col.get_note(nid)
            except Exception as e:
                errors.append(f"Note {nid}: {e}")
                continue
            preview.append(_note_to_dict(note))
        return {"wouldDelete": preview, "errors": errors}

    mw.col.remove_notes(note_ids)
    return {"deletedCount": len(note_ids)}


def move_notes(note_ids: list, deck: str) -> None:
    card_ids = []
    for nid in note_ids:
        note = mw.col.get_note(nid)
        card_ids.extend(note.card_ids())
    if not card_ids:
        raise ValueError("No cards found for the given note IDs")
    deck_id = mw.col.decks.id(deck, create=True)
    mw.col.set_deck(card_ids, deck_id)


def _resolve_note_ids(note_ids: list, query: str) -> list:
    if note_ids and query:
        raise ValueError("Pass either noteIds or query, not both")
    if query:
        return list(mw.col.find_notes(query))
    if not note_ids:
        raise ValueError("Either noteIds or query is required")
    return note_ids


def add_tags(note_ids: list = None, tags: list = None, query: str = None) -> dict:
    note_ids = _resolve_note_ids(note_ids, query)
    for t in tags:
        if " " in t:
            raise ValueError(f"Tag '{t}' must not contain spaces")
    mw.col.tags.bulk_add(note_ids, " ".join(tags))
    return {"noteCount": len(note_ids)}


def remove_tags(note_ids: list = None, tags: list = None, query: str = None) -> dict:
    note_ids = _resolve_note_ids(note_ids, query)
    for t in tags:
        if " " in t:
            raise ValueError(f"Tag '{t}' must not contain spaces")
    mw.col.tags.bulk_remove(note_ids, " ".join(tags))
    return {"noteCount": len(note_ids)}


def batch_update_fields(
    query: str,
    field: str,
    find: str,
    replace: str,
    is_regex: bool = False,
    dry_run: bool = True,
    limit: int = 20,
) -> dict:
    if not find.strip():
        raise ValueError("find must not be empty or whitespace-only")

    note_ids = list(mw.col.find_notes(query))
    changed_examples = []
    changed_count = 0
    errors = []
    notes_to_write = []

    for nid in note_ids:
        try:
            note = mw.col.get_note(nid)
        except Exception as e:
            errors.append(f"Note {nid}: {e}")
            continue

        fields = dict(note.items())
        if field not in fields:
            continue

        before = fields[field]
        if is_regex:
            after = re.sub(find, replace, before)
        else:
            after = before.replace(find, replace)

        if after == before:
            continue

        changed_count += 1
        if len(changed_examples) < limit:
            changed_examples.append({"noteId": nid, "before": before, "after": after})

        if not dry_run:
            note[field] = after
            notes_to_write.append(note)

    if not dry_run and notes_to_write:
        mw.col.update_notes(notes_to_write)

    return {
        "matched": len(note_ids),
        "changedCount": changed_count,
        "changed": changed_examples,
        "truncated": changed_count > len(changed_examples),
        "errors": errors,
    }
