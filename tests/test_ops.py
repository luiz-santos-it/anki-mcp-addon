from unittest.mock import MagicMock

from tools.ops import create_restore_point, undo_last_operation


def test_undoes_when_something_pending(col):
    col.undo_status.return_value = MagicMock(undo="Add Note")
    result = undo_last_operation()
    col.undo.assert_called_once()
    assert result == {"undone": True, "operation": "Add Note", "operations": ["Add Note"]}


def test_reports_nothing_to_undo(col):
    col.undo_status.return_value = MagicMock(undo="")
    result = undo_last_operation()
    col.undo.assert_not_called()
    assert result == {"undone": False, "operation": None, "operations": []}


def test_undoes_multiple_steps(col):
    col.undo_status.side_effect = [
        MagicMock(undo="Add Note"),
        MagicMock(undo="Update Note"),
    ]
    result = undo_last_operation(steps=2)
    assert col.undo.call_count == 2
    assert result == {
        "undone": True,
        "operation": "Add Note",
        "operations": ["Add Note", "Update Note"],
    }


def test_stops_early_when_nothing_left_to_undo(col):
    col.undo_status.side_effect = [
        MagicMock(undo="Add Note"),
        MagicMock(undo=""),
    ]
    result = undo_last_operation(steps=5)
    assert col.undo.call_count == 1
    assert result["operations"] == ["Add Note"]


def test_creates_backup(col, mw_mock):
    mw_mock.pm.backupFolder.return_value = "/profile/backups"
    col.create_backup.return_value = True
    result = create_restore_point()
    col.create_backup.assert_called_once_with(
        backup_folder="/profile/backups", force=True, wait_for_completion=True
    )
    assert result == {"created": True, "backupFolder": "/profile/backups"}


def test_reports_no_backup_when_unchanged(col, mw_mock):
    mw_mock.pm.backupFolder.return_value = "/profile/backups"
    col.create_backup.return_value = False
    result = create_restore_point()
    assert result == {"created": False, "backupFolder": "/profile/backups"}
