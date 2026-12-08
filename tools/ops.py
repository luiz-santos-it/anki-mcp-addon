from aqt import mw


def undo_last_operation() -> dict:
    operation = mw.col.undo_status().undo
    if not operation:
        return {"undone": False, "operation": None}
    mw.col.undo()
    return {"undone": True, "operation": operation}
