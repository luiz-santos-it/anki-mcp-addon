from unittest.mock import MagicMock

from tools.ops import undo_last_operation


def test_undoes_when_something_pending(col):
    col.undo_status.return_value = MagicMock(undo="Add Note")
    result = undo_last_operation()
    col.undo.assert_called_once()
    assert result == {"undone": True, "operation": "Add Note"}


def test_reports_nothing_to_undo(col):
    col.undo_status.return_value = MagicMock(undo="")
    result = undo_last_operation()
    col.undo.assert_not_called()
    assert result == {"undone": False, "operation": None}
