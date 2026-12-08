from aqt import mw


def undo_last_operation(steps: int = 1) -> dict:
    operations = []
    for _ in range(steps):
        operation = mw.col.undo_status().undo
        if not operation:
            break
        mw.col.undo()
        operations.append(operation)
    return {
        "undone": bool(operations),
        "operation": operations[0] if operations else None,
        "operations": operations,
    }


def create_restore_point() -> dict:
    backup_folder = mw.pm.backupFolder()
    created = mw.col.create_backup(
        backup_folder=backup_folder, force=True, wait_for_completion=True
    )
    return {"created": bool(created), "backupFolder": backup_folder}
