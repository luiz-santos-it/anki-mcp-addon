from types import SimpleNamespace

import pytest

from tools.notetypes import create_note_type, get_note_type_info, list_note_types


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
