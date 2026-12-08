from aqt import mw


def list_tags() -> list:
    return sorted(mw.col.tags.all())


def rename_tag(old_name: str, new_name: str) -> dict:
    if old_name not in mw.col.tags.all():
        raise ValueError(f"Tag '{old_name}' not found")
    result = mw.col.tags.rename(old_name, new_name)
    return {"renamed": old_name, "to": new_name, "noteCount": result.count}
