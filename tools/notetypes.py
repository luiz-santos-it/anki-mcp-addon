from aqt import mw


def list_note_types() -> dict:
    note_types = []
    for nt in mw.col.models.all_names_and_ids():
        model = mw.col.models.by_name(nt.name)
        fields = [f["name"] for f in model["flds"]] if model else []
        note_types.append({"name": nt.name, "fields": fields})
    return {"noteTypes": note_types}


def get_note_type_info(name: str) -> dict:
    model = mw.col.models.by_name(name)
    if model is None:
        raise ValueError(f"Note type '{name}' not found")
    return {
        "name": name,
        "fields": [f["name"] for f in model["flds"]],
        "templates": [
            {"name": t["name"], "qfmt": t["qfmt"], "afmt": t["afmt"]}
            for t in model["tmpls"]
        ],
        "css": model.get("css", ""),
    }


def create_note_type(name: str, fields: list, css: str = "") -> dict:
    if mw.col.models.by_name(name) is not None:
        raise ValueError(f"Note type '{name}' already exists")

    if not fields:
        raise ValueError("At least one field is required")

    model = mw.col.models.new(name)
    for field_name in fields:
        field = mw.col.models.new_field(field_name)
        mw.col.models.add_field(model, field)

    front = fields[0] if fields else ""
    qfmt = f"{{{{{front}}}}}"
    afmt = qfmt
    if len(fields) > 1:
        afmt = f"{qfmt}<hr>{{{{{fields[1]}}}}}"

    template = mw.col.models.new_template("Card 1")
    template["qfmt"] = qfmt
    template["afmt"] = afmt
    mw.col.models.add_template(model, template)

    if css:
        model["css"] = css

    mw.col.models.add_dict(model)
    return {"name": name, "fields": fields}


def convert_note_type(note_ids: list, new_note_type: str, dry_run: bool = False) -> dict:
    new_model = mw.col.models.by_name(new_note_type)
    if new_model is None:
        raise ValueError(f"Note type '{new_note_type}' not found")

    old_notetype_id = mw.col.models.get_single_notetype_of_notes(note_ids)
    info = mw.col.models.change_notetype_info(
        old_notetype_id=old_notetype_id, new_notetype_id=new_model["id"]
    )
    req = info.input
    del req.note_ids[:]
    req.note_ids.extend(note_ids)

    field_mapping = [
        {
            "newField": new_name,
            "fromOldField": info.old_field_names[old_idx] if old_idx != -1 else None,
        }
        for new_name, old_idx in zip(info.new_field_names, req.new_fields)
    ]

    if not dry_run:
        mw.col.models.change_notetype_of_notes(req)

    return {
        "dryRun": dry_run,
        "convertedCount": 0 if dry_run else len(note_ids),
        "fieldMapping": field_mapping,
    }
