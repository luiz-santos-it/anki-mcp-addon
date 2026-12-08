from unittest.mock import MagicMock
import pytest
from tools.tags import list_tags, rename_tag


class TestListTags:
    def test_returns_sorted_tags(self, col):
        col.tags.all.return_value = ["redes", "direito", "recall-completo"]

        result = list_tags()

        assert result == ["direito", "recall-completo", "redes"]


class TestRenameTag:
    def test_renames_and_returns_note_count(self, col):
        col.tags.all.return_value = ["redes"]
        col.tags.rename.return_value = MagicMock(count=12)

        result = rename_tag("redes", "redes::geral")

        col.tags.rename.assert_called_once_with("redes", "redes::geral")
        assert result == {"renamed": "redes", "to": "redes::geral", "noteCount": 12}

    def test_raises_when_tag_not_found(self, col):
        col.tags.all.return_value = ["direito"]

        with pytest.raises(ValueError, match="not found"):
            rename_tag("ghost", "new")
