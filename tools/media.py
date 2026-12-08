import base64
import os
import tempfile
from pathlib import Path

from aqt import mw

# Shape names and property keys Anki's image-occlusion cloze parser
# understands (rslib/src/image_occlusion/imageocclusion.rs). Unknown
# properties are silently dropped by Anki rather than rejected, so this
# is informational, not enforced here.
IO_SHAPES = {"rect", "ellipse", "polygon", "text"}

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


def _escape_io_value(value) -> str:
    return str(value).replace("\\", "\\\\").replace(":", "\\:")


def _build_occlusions(shapes: list) -> str:
    tokens = []
    for shape in shapes:
        name = shape["shape"]
        if name not in IO_SHAPES:
            raise ValueError(f"Unknown shape '{name}'. Must be one of {sorted(IO_SHAPES)}")
        ordinals = shape.get("ordinals") or [1]
        ordinal_str = ",".join(str(o) for o in ordinals)
        parts = [name]
        for key, value in shape.get("properties", {}).items():
            parts.append(f"{key}={_escape_io_value(value)}")
        tokens.append(f"{{{{c{ordinal_str}::image-occlusion:{':'.join(parts)}}}}}")
    return "".join(tokens)


def create_image_occlusion_note(
    filename: str,
    data_base64: str,
    shapes: list,
    header: str = "",
    back_extra: str = "",
    tags: list = None,
) -> dict:
    ext = Path(filename).suffix.lower()
    if ext not in IMAGE_EXTS:
        raise ValueError(
            f"Unsupported file extension '{ext}'. Image occlusion needs an image "
            f"({sorted(IMAGE_EXTS)})."
        )
    if not shapes:
        raise ValueError("At least one shape is required")

    occlusions = _build_occlusions(shapes)
    data = base64.b64decode(data_base64)

    fd, temp_path = tempfile.mkstemp(suffix=ext)
    os.close(fd)
    try:
        with open(temp_path, "wb") as f:
            f.write(data)

        mw.col.add_image_occlusion_notetype()
        notetype = mw.col.models.by_name("Image Occlusion")
        if notetype is None:
            raise ValueError("Image Occlusion note type not available in this Anki version")

        mw.col.add_image_occlusion_note(
            notetype_id=notetype["id"],
            image_path=temp_path,
            occlusions=occlusions,
            header=header,
            back_extra=back_extra,
            tags=tags or [],
        )
    finally:
        os.unlink(temp_path)

    return {"shapeCount": len(shapes)}
