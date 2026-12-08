from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from tools.notetypes import (
    convert_note_type,
    create_note_type,
    get_note_type_info,
    list_note_types,
)


class TestListNoteTypes:
    def test_list_note_types(self, col):
        col.models.all_names_and_ids.return_value = [
            SimpleNamespace(name="Basic"),
            SimpleNamespace(name="Cloze"),
        ]
        col.models.by_name.side_effect = lambda n: {
            "flds": [{"name": "Front"}, {"name": "Back"}]
        }

        result = list_note_types()

        assert result["noteTypes"][0]["name"] == "Basic"
        assert result["noteTypes"][0]["fields"] == ["Front", "Back"]
        assert result["noteTypes"][1]["name"] == "Cloze"


class TestGetNoteTypeInfo:
    def test_raises_when_missing(self, col):
        col.models.by_name.return_value = None

        with pytest.raises(ValueError, match="not found"):
            get_note_type_info("Nope")

    def test_returns_fields_templates_and_css(self, col):
        col.models.by_name.return_value = {
            "name": "Cloze",
            "flds": [{"name": "Text"}, {"name": "Back Extra"}],
            "tmpls": [
                {"name": "Cloze", "qfmt": "{{cloze:Text}}", "afmt": "{{cloze:Text}}<br>{{Back Extra}}"}
            ],
            "css": ".card { color: black; }",
        }

        result = get_note_type_info("Cloze")

        assert result["name"] == "Cloze"
        assert result["fields"] == ["Text", "Back Extra"]
        assert result["templates"] == [
            {"name": "Cloze", "qfmt": "{{cloze:Text}}", "afmt": "{{cloze:Text}}<br>{{Back Extra}}"}
        ]
        assert result["css"] == ".card { color: black; }"


class TestCreateNoteType:
    def test_raises_when_name_exists(self, col):
        col.models.by_name.return_value = {"name": "MyType"}

        with pytest.raises(ValueError, match="already exists"):
            create_note_type("MyType", ["Front", "Back"])

    def test_raises_when_fields_empty(self, col):
        col.models.by_name.return_value = None

        with pytest.raises(ValueError, match="field"):
            create_note_type("Concurso", [])

    def test_builds_fields_and_adds_model(self, col):
        col.models.by_name.return_value = None
        fake_model = {"flds": [], "tmpls": []}
        col.models.new.return_value = fake_model
        col.models.new_field.side_effect = lambda n: {"name": n}
        template_mock = {"name": "Card 1"}
        col.models.new_template.return_value = template_mock

        result = create_note_type("Concurso", ["Front", "Back", "Fonte"])

        assert col.models.add_field.call_count == 3
        col.models.add_template.assert_called_once_with(fake_model, template_mock)
        col.models.add_dict.assert_called_once_with(fake_model)
        assert result == {"name": "Concurso", "fields": ["Front", "Back", "Fonte"]}

    def test_sets_css_when_given(self, col):
        col.models.by_name.return_value = None
        fake_model = {"flds": [], "tmpls": []}
        col.models.new.return_value = fake_model
        col.models.new_field.side_effect = lambda n: {"name": n}
        col.models.new_template.return_value = {"name": "Card 1"}

        create_note_type("Concurso", ["Front", "Back"], css=".card { color: red; }")

        assert fake_model["css"] == ".card { color: red; }"


class TestConvertNoteType:
    def _setup_info(self, col, old_fields, new_fields, new_fields_mapping):
        col.models.by_name.return_value = {"name": "Concurso", "id": 55}
        col.models.get_single_notetype_of_notes.return_value = 10
        req = SimpleNamespace(note_ids=[], new_fields=new_fields_mapping)
        info = SimpleNamespace(
            input=req,
            old_field_names=old_fields,
            new_field_names=new_fields,
        )
        col.models.change_notetype_info.return_value = info
        return req

    def test_raises_when_new_type_not_found(self, col):
        col.models.by_name.return_value = None

        with pytest.raises(ValueError, match="not found"):
            convert_note_type([1, 2], "Ghost")

    def test_dry_run_previews_mapping_without_converting(self, col):
        req = self._setup_info(
            col,
            old_fields=["Front", "Back"],
            new_fields=["Front", "Back", "Fonte"],
            new_fields_mapping=[0, 1, -1],
        )

        result = convert_note_type([1, 2, 3], "Concurso", dry_run=True)

        col.models.change_notetype_of_notes.assert_not_called()
        assert result["dryRun"] is True
        assert result["convertedCount"] == 0
        assert result["fieldMapping"] == [
            {"newField": "Front", "fromOldField": "Front"},
            {"newField": "Back", "fromOldField": "Back"},
            {"newField": "Fonte", "fromOldField": None},
        ]
        assert req.note_ids == [1, 2, 3]

    def test_converts_when_not_dry_run(self, col):
        req = self._setup_info(
            col,
            old_fields=["Front", "Back"],
            new_fields=["Front", "Back"],
            new_fields_mapping=[0, 1],
        )

        result = convert_note_type([1, 2], "Concurso")

        col.models.change_notetype_of_notes.assert_called_once_with(req)
        assert result == {
            "dryRun": False,
            "convertedCount": 2,
            "fieldMapping": [
                {"newField": "Front", "fromOldField": "Front"},
                {"newField": "Back", "fromOldField": "Back"},
            ],
        }

    def test_uses_old_notetype_from_the_notes_themselves(self, col):
        self._setup_info(col, ["Front"], ["Front"], [0])

        convert_note_type([7, 8], "Concurso", dry_run=True)

        col.models.get_single_notetype_of_notes.assert_called_once_with([7, 8])
        col.models.change_notetype_info.assert_called_once_with(
            old_notetype_id=10, new_notetype_id=55
        )
