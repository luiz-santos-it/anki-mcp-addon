import base64
from pathlib import Path

from aqt import mw

# Extension allow-lists, matching Anki's actual supported media formats
# (docs.ankiweb.net/media.html) rather than an arbitrary subset.
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".gif", ".svg", ".webp", ".ico", ".bmp"}
AV_EXTS = {
    ".mp3", ".ogg", ".wav", ".flac", ".m4a", ".3gp", ".spx", ".oga",
    ".webm", ".avi", ".mov", ".mp4", ".mpg", ".mpeg", ".mkv",
}


def add_media(note_id: int, field: str, filename: str, data_base64: str) -> dict:
    note = mw.col.get_note(note_id)
    if field not in note.keys():
        raise ValueError(f"Field '{field}' not found on note {note_id}")

    ext = Path(filename).suffix.lower()
    if ext in IMAGE_EXTS:
        tag_template = ' <img src="{stored}">'
    elif ext in AV_EXTS:
        tag_template = " [sound:{stored}]"
    else:
        raise ValueError(
            f"Unsupported file extension '{ext}'. Anki accepts images "
            f"({sorted(IMAGE_EXTS)}) or audio/video ({sorted(AV_EXTS)})."
        )

    data = base64.b64decode(data_base64)
    stored_filename = mw.col.media.write_data(filename, data)

    note[field] = note[field] + tag_template.format(stored=stored_filename)
    mw.col.update_note(note)

    return {"storedFilename": stored_filename, "fields": dict(note.items())}
