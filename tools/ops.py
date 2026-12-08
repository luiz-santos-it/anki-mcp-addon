from aqt import mw


def undo_last_operation() -> dict:
    operation = mw.col.undo_status().undo
    if not operation:
        return {"undone": False, "operation": None}
    mw.col.undo()
    return {"undone": True, "operation": operation}


def create_restore_point() -> dict:
    backup_folder = mw.pm.backupFolder()
    created = mw.col.create_backup(
        backup_folder=backup_folder, force=True, wait_for_completion=True
    )
    return {"created": bool(created), "backupFolder": backup_folder}
