from unittest.mock import MagicMock, call
import pytest
from tools.notes import (
    search_notes, create_notes, update_note, delete_notes,
    move_notes, add_tags, remove_tags, batch_update_fields,
)


def _make_note(note_id=101, model="Basic", fields=None, tags=None, card_ids=None):
    n = MagicMock()
    n.id = note_id
    n.note_type.return_value = {"name": model}
    n.items.return_value = list((fields or {"Front": "Q", "Back": "A"}).items())
    n.tags = tags or []
    n.card_ids.return_value = card_ids or []
    return n


class TestSearchNotes:
    def test_returns_notes_with_correct_shape(self, col):
        note = _make_note(101, fields={"Front": "Q", "Back": "A"}, card_ids=[1])
        col.find_notes.return_value = [101]
        col.get_note.return_value = note

        result = search_notes("deck:Default")

        assert result["total"] == 1
        assert result["offset"] == 0
        assert result["notes"][0]["noteId"] == 101
        assert result["notes"][0]["fields"] == {"Front": "Q", "Back": "A"}

    def test_returns_empty_when_no_results(self, col):
        col.find_notes.return_value = []

        result = search_notes("deck:Empty")

        assert result == {"total": 0, "offset": 0, "notes": []}
        col.get_note.assert_not_called()

    def test_applies_offset_and_limit(self, col):
        col.find_notes.return_value = [1, 2, 3, 4, 5]
        col.get_note.return_value = _make_note()

        result = search_notes("*", limit=2, offset=2)

        assert result["total"] == 5
        assert col.get_note.call_count == 2
        col.get_note.assert_any_call(3)
        col.get_note.assert_any_call(4)

    def test_passes_query_to_find_notes(self, col):
        col.find_notes.return_value = []
        search_notes("Front:*keyword*")
        col.find_notes.assert_called_once_with("Front:*keyword*")


class TestCreateNotes:
    def test_creates_basic_note_returns_full_note(self, col):
        fake_note = MagicMock()
        fake_note.id = 200
        fake_note.note_type.return_value = {"name": "Basic"}
        fake_note.items.return_value = [("Front", "F"), ("Back", "B")]
        fake_note.tags = []
        fake_note.card_ids.return_value = [1]
        col.models.by_name.return_value = {"name": "Basic"}
        col.decks.id.return_value = 1
        col.new_note.return_value = fake_note

        result = create_notes([{"noteType": "Basic", "deck": "Default", "front": "F", "back": "B"}])

        assert result["created"] == [{
            "noteId": 200, "modelName": "Basic",
            "fields": {"Front": "F", "Back": "B"}, "tags": [], "cards": [1],
        }]
        assert result["errors"] == []
        fake_note.__setitem__.assert_any_call("Front", "F")
        fake_note.__setitem__.assert_any_call("Back", "B")

    def test_creates_cloze_note(self, col):
        fake_note = MagicMock()
        fake_note.id = 201
        fake_note.note_type.return_value = {"name": "Cloze"}
        fake_note.items.return_value = [("Text", "{{c1::test}}"), ("Back Extra", "")]
        fake_note.tags = []
        fake_note.card_ids.return_value = [2]
        col.models.by_name.return_value = {"name": "Cloze"}
        col.decks.id.return_value = 1
        col.new_note.return_value = fake_note

        result = create_notes([{"noteType": "Cloze", "deck": "Default", "text": "{{c1::test}}"}])

        assert result["created"][0]["noteId"] == 201
        assert result["errors"] == []
        fake_note.__setitem__.assert_any_call("Text", "{{c1::test}}")

    def test_records_error_when_model_not_found(self, col):
        col.models.by_name.return_value = None

        result = create_notes([{"noteType": "Basic", "deck": "Default"}])

        assert result["created"] == []
        assert len(result["errors"]) == 1
        assert "Note 1" in result["errors"][0]

    def test_unknown_note_type_produces_error(self, col):
        result = create_notes([{"noteType": "Unknown", "deck": "Default"}])

        assert result["created"] == []
        assert "Note 1" in result["errors"][0]
        assert "Unknown" in result["errors"][0]

    def test_partial_success(self, col):
        def by_name(name):
            return {"name": name} if name == "Basic" else None

        col.models.by_name.side_effect = by_name

        note1 = MagicMock()
        note1.id = 10
        note1.note_type.return_value = {"name": "Basic"}
        note1.items.return_value = [("Front", "F"), ("Back", "B")]
        note1.tags = []
        note1.card_ids.return_value = [1]
        col.decks.id.return_value = 1
        col.new_note.return_value = note1

        result = create_notes([
            {"noteType": "Basic", "deck": "D", "front": "F", "back": "B"},
            {"noteType": "Cloze", "deck": "D"},  # Cloze model not found in this mock
        ])

        assert result["created"][0]["noteId"] == 10
        assert len(result["errors"]) == 1

    def test_field_assignment_error_is_recorded_without_losing_earlier_successes(self, col):
        good_note = MagicMock()
        good_note.id = 1
        good_note.note_type.return_value = {"name": "Basic"}
        good_note.items.return_value = [("Front", "F1"), ("Back", "B1")]
        good_note.tags = []
        good_note.card_ids.return_value = [1]
        bad_note = MagicMock()
        bad_note.__setitem__.side_effect = KeyError("no such field")
        col.new_note.side_effect = [good_note, bad_note]
        col.models.by_name.return_value = {"name": "Basic"}
        col.decks.id.return_value = 1

        result = create_notes([
            {"noteType": "Basic", "deck": "D", "front": "F1", "back": "B1"},
            {"noteType": "Basic", "deck": "D", "front": "F2", "back": "B2"},
        ])

        assert result["created"][0]["noteId"] == 1
        assert len(result["errors"]) == 1
        assert "Note 2" in result["errors"][0]

    def test_rejects_missing_deck(self, col):
        result = create_notes([{"noteType": "Basic", "front": "F", "back": "B"}])

        assert result["created"] == []
        assert len(result["errors"]) == 1
        assert "Note 1" in result["errors"][0]
        assert "deck is required" in result["errors"][0]

    def test_rejects_null_deck_without_raising(self, col):
        result = create_notes([{"noteType": "Basic", "deck": None, "front": "F", "back": "B"}])

        assert result["created"] == []
        assert len(result["errors"]) == 1
        assert "Note 1" in result["errors"][0]
        assert "deck is required" in result["errors"][0]

    def test_rejects_blank_deck(self, col):
        result = create_notes([{"noteType": "Basic", "deck": "   ", "front": "F", "back": "B"}])

        assert result["created"] == []
        assert len(result["errors"]) == 1
        assert "Note 1" in result["errors"][0]
        assert "deck is required" in result["errors"][0]


class TestUpdateNote:
    def test_updates_fields(self, col):
        fake_note = _make_note()
        col.get_note.return_value = fake_note

        update_note(101, {"Front": "new front"})

        col.get_note.assert_called_once_with(101)
        fake_note.__setitem__.assert_called_once_with("Front", "new front")
        col.update_note.assert_called_once_with(fake_note)

    def test_update_note_returns_updated_note(self, col):
        fake_note = MagicMock()
        fake_note.note_type.return_value = {"name": "Basic"}
        fake_note.items.return_value = [("Front", "new front")]
        fake_note.tags = []
        fake_note.card_ids.return_value = [5]
        col.get_note.return_value = fake_note

        result = update_note(101, {"Front": "new front"})

        assert result["fields"] == {"Front": "new front"}
        assert result["cards"] == [5]

    def test_raises_on_empty_fields(self, col):
        with pytest.raises(ValueError, match="At least one field"):
            update_note(101, {})


class TestCreateNotesDryRun:
    def test_create_notes_dry_run_does_not_write(self, col):
        col.models.by_name.return_value = {"name": "Basic"}
        col.find_notes.return_value = []

        result = create_notes(
            [{"noteType": "Basic", "deck": "Default", "front": "F", "back": "B"}],
            dry_run=True,
        )

        col.add_note.assert_not_called()
        assert result["created"][0]["fields"] == {"Front": "F", "Back": "B"}
        assert "noteId" not in result["created"][0]

    def test_create_notes_dry_run_warns_on_front_equals_back(self, col):
        col.models.by_name.return_value = {"name": "Basic"}
        col.find_notes.return_value = []

        result = create_notes(
            [{"noteType": "Basic", "deck": "Default", "front": "X", "back": "X"}],
            dry_run=True,
        )

        assert any("Front" in w or "Back" in w for w in result["created"][0]["warnings"])


class TestUpdateNoteDryRun:
    def test_update_note_dry_run_does_not_write(self, col):
        fake_note = MagicMock()
        fake_note.items.return_value = [("Front", "old")]
        col.get_note.return_value = fake_note

        result = update_note(101, {"Front": "new"}, dry_run=True)

        col.update_note.assert_not_called()
        assert result["fields"]["Front"] == "new"

    def test_update_note_dry_run_warns_on_unknown_field(self, col):
        fake_note = MagicMock()
        fake_note.items.return_value = [("Front", "old"), ("Back", "A")]
        fake_note.keys.return_value = ["Front", "Back"]
        fake_note.note_type.return_value = {"name": "Basic"}
        col.get_note.return_value = fake_note
        col.find_notes.return_value = []

        result = update_note(101, {"NonexistentField": "x"}, dry_run=True)

        assert any("NonexistentField" in w for w in result["warnings"])
        col.update_note.assert_not_called()

    def test_update_note_dry_run_excludes_self_from_duplicate_scan(self, col):
        fake_note = MagicMock()
        fake_note.note_type.return_value = {"name": "Basic"}
        fake_note.items.return_value = [("Front", "X"), ("Back", "Y")]
        col.get_note.return_value = fake_note
        col.find_notes.return_value = [101]

        result = update_note(101, {"Front": "X"}, dry_run=True)

        col.find_notes.assert_called_once()
        assert result["warnings"] == [] or all("duplicate" not in w.lower() for w in result["warnings"])


class TestDeleteNotes:
    def test_calls_remove_notes(self, col):
        result = delete_notes([1, 2, 3])
        col.remove_notes.assert_called_once_with([1, 2, 3])
        assert result == {"deletedCount": 3}

    def test_dry_run_previews_without_deleting(self, col):
        n1 = _make_note(1, fields={"Front": "F1", "Back": "B1"})
        col.get_note.side_effect = [n1]

        result = delete_notes([1], dry_run=True)

        col.remove_notes.assert_not_called()
        assert len(result["wouldDelete"]) == 1
        assert result["wouldDelete"][0]["fields"]["Front"] == "F1"

    def test_dry_run_reports_missing_note_as_error(self, col):
        col.get_note.side_effect = Exception("not found")

        result = delete_notes([999], dry_run=True)

        col.remove_notes.assert_not_called()
        assert result["wouldDelete"] == []
        assert len(result["errors"]) == 1


class TestMoveNotes:
    def test_resolves_notes_to_cards_and_moves(self, col):
        n1 = _make_note(card_ids=[10, 11])
        n2 = _make_note(card_ids=[12])
        col.get_note.side_effect = [n1, n2]
        col.decks.id.return_value = 42

        move_notes([1, 2], "TargetDeck")

        col.set_deck.assert_called_once_with([10, 11, 12], 42)
        col.decks.id.assert_called_once_with("TargetDeck", create=True)

    def test_raises_when_no_cards_found(self, col):
        col.get_note.return_value = _make_note(card_ids=[])

        with pytest.raises(ValueError, match="No cards found"):
            move_notes([99], "TargetDeck")


class TestAddTags:
    def test_calls_bulk_add_with_space_joined_tags(self, col):
        add_tags([1, 2], ["concurso", "direito::constitucional"])
        col.tags.bulk_add.assert_called_once_with(
            [1, 2], "concurso direito::constitucional"
        )

    def test_raises_when_tag_contains_space(self, col):
        with pytest.raises(ValueError, match="must not contain spaces"):
            add_tags([1], ["tag with space"])

    def test_resolves_note_ids_from_query(self, col):
        col.find_notes.return_value = [10, 11]
        result = add_tags(tags=["redes"], query="deck:Transpetro::Redes")
        col.tags.bulk_add.assert_called_once_with([10, 11], "redes")
        assert result == {"noteCount": 2}

    def test_raises_when_neither_note_ids_nor_query(self, col):
        with pytest.raises(ValueError, match="noteIds or query"):
            add_tags(tags=["redes"])

    def test_raises_when_both_note_ids_and_query(self, col):
        with pytest.raises(ValueError, match="not both"):
            add_tags([1], tags=["redes"], query="deck:X")


class TestRemoveTags:
    def test_calls_bulk_remove_with_space_joined_tags(self, col):
        remove_tags([5], ["old-tag", "another"])
        col.tags.bulk_remove.assert_called_once_with([5], "old-tag another")

    def test_raises_when_tag_contains_space(self, col):
        with pytest.raises(ValueError, match="must not contain spaces"):
            remove_tags([5], ["tag with space"])

    def test_resolves_note_ids_from_query(self, col):
        col.find_notes.return_value = [7]
        result = remove_tags(tags=["old"], query="tag:old")
        col.tags.bulk_remove.assert_called_once_with([7], "old")
        assert result == {"noteCount": 1}


class TestBatchUpdateFields:
    def test_batch_update_fields_dry_run_previews_without_writing(self, col):
        n1 = _make_note(1, fields={"Front": "foo bar"})
        col.find_notes.return_value = [1]
        col.get_note.return_value = n1

        result = batch_update_fields("deck:Default", "Front", "foo", "baz")

        assert result["changed"] == [{"noteId": 1, "before": "foo bar", "after": "baz bar"}]
        col.update_note.assert_not_called()

    def test_batch_update_fields_writes_when_dry_run_false(self, col):
        n1 = _make_note(1, fields={"Front": "foo bar"})
        col.find_notes.return_value = [1]
        col.get_note.return_value = n1

        batch_update_fields("deck:Default", "Front", "foo", "baz", dry_run=False)

        col.update_notes.assert_called_once_with([n1])
        n1.__setitem__.assert_any_call("Front", "baz bar")

    def test_batch_update_fields_writes_all_changed_notes_in_one_call(self, col):
        n1 = _make_note(1, fields={"Front": "foo bar"})
        n2 = _make_note(2, fields={"Front": "no match"})
        n3 = _make_note(3, fields={"Front": "foo baz"})
        col.find_notes.return_value = [1, 2, 3]
        col.get_note.side_effect = [n1, n2, n3]

        batch_update_fields("deck:Default", "Front", "foo", "qux", dry_run=False)

        col.update_notes.assert_called_once_with([n1, n3])

    def test_batch_update_fields_skips_notes_without_match(self, col):
        n1 = _make_note(1, fields={"Front": "no match here"})
        col.find_notes.return_value = [1]
        col.get_note.return_value = n1

        result = batch_update_fields("deck:Default", "Front", "foo", "baz")

        assert result["changed"] == []

    def test_batch_update_fields_supports_regex(self, col):
        n1 = _make_note(1, fields={"Front": "item (a) text"})
        col.find_notes.return_value = [1]
        col.get_note.return_value = n1

        result = batch_update_fields("deck:Default", "Front", r"\(([a-z])\)", r"[\1]", is_regex=True)

        assert result["changed"][0]["after"] == "item [a] text"

    def test_batch_update_fields_rejects_empty_find(self, col):
        with pytest.raises(ValueError, match="find"):
            batch_update_fields("deck:Default", "Front", "", "x")

    def test_batch_update_fields_rejects_whitespace_only_find(self, col):
        with pytest.raises(ValueError, match="find"):
            batch_update_fields("deck:Default", "Front", "   ", "x")

    def test_batch_update_fields_skips_notes_missing_the_field(self, col):
        n1 = _make_note(1, fields={"Back": "foo bar"})
        col.find_notes.return_value = [1]
        col.get_note.return_value = n1

        result = batch_update_fields("deck:Default", "Front", "foo", "baz")

        assert result["changed"] == []

    def test_batch_update_fields_reports_matched_count(self, col):
        n1 = _make_note(1, fields={"Front": "foo bar"})
        n2 = _make_note(2, fields={"Front": "no match"})
        col.find_notes.return_value = [1, 2]
        col.get_note.side_effect = [n1, n2]

        result = batch_update_fields("deck:Default", "Front", "foo", "baz")

        assert result["matched"] == 2
        assert len(result["changed"]) == 1

    def test_batch_update_fields_caps_examples_at_limit_but_reports_true_count(self, col):
        notes = [_make_note(i, fields={"Front": "foo bar"}) for i in range(1, 4)]
        col.find_notes.return_value = [1, 2, 3]
        col.get_note.side_effect = notes

        result = batch_update_fields(
            "deck:Default", "Front", "foo", "baz", limit=2
        )

        assert result["matched"] == 3
        assert result["changedCount"] == 3
        assert len(result["changed"]) == 2
        assert result["truncated"] is True

    def test_batch_update_fields_limit_does_not_restrict_what_gets_written(self, col):
        notes = [_make_note(i, fields={"Front": "foo bar"}) for i in range(1, 4)]
        col.find_notes.return_value = [1, 2, 3]
        col.get_note.side_effect = notes

        batch_update_fields(
            "deck:Default", "Front", "foo", "baz", dry_run=False, limit=1
        )

        written = col.update_notes.call_args[0][0]
        assert len(written) == 3

    def test_batch_update_fields_not_truncated_when_under_limit(self, col):
        n1 = _make_note(1, fields={"Front": "foo bar"})
        col.find_notes.return_value = [1]
        col.get_note.side_effect = [n1]

        result = batch_update_fields("deck:Default", "Front", "foo", "baz")

        assert result["changedCount"] == 1
        assert result["truncated"] is False
