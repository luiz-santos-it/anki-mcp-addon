"""Pure-stdlib sanity/duplicate checks for note content.

No Anki imports here: callers (tools/notes.py) fetch candidate note data
via `mw.col` and pass it in as plain dicts/strings.
"""
import difflib


def front_equals_back(fields: dict, front_key: str, back_key: str) -> str | None:
    """Warn when two fields hold the exact same text (after stripping)."""
    front = fields.get(front_key, "").strip()
    back = fields.get(back_key, "").strip()
    if front == back:
        return f"{front_key} and {back_key} are identical."
    return None


def find_near_duplicates(candidate_text: str, existing: list[dict], threshold: float = 0.85) -> list[dict]:
    """Return entries from `existing` ({"noteId", "text"}) whose text is
    similar enough to `candidate_text`, sorted by similarity descending.
    Each returned dict gets a "ratio" key added.
    """
    matches = []
    for entry in existing:
        ratio = difflib.SequenceMatcher(None, candidate_text, entry["text"]).ratio()
        if ratio >= threshold:
            matches.append({**entry, "ratio": ratio})
    matches.sort(key=lambda m: m["ratio"], reverse=True)
    return matches


def missing_field_warning(fields: dict, required_key: str) -> str | None:
    """Warn when `required_key` is absent or blank in `fields`."""
    value = fields.get(required_key, "")
    if not value.strip():
        return f"{required_key} is missing or empty."
    return None
