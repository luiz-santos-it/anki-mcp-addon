from unittest.mock import MagicMock

import pytest

from tools.media import add_media


def test_add_media_image_appends_img_tag(col):
    fake_note = MagicMock()
    fake_note.keys.return_value = ["Front", "Back"]
    fake_note.__getitem__.return_value = "existing"
    fake_note.items.return_value = [("Front", "existing"), ("Back", "")]
    col.get_note.return_value = fake_note
    col.media.write_data.return_value = "diagram.svg"

    result = add_media(101, "Front", "diagram.svg", "PHN2Zz48L3N2Zz4=")

    col.media.write_data.assert_called_once_with("diagram.svg", b"<svg></svg>")
    fake_note.__setitem__.assert_any_call("Front", 'existing <img src="diagram.svg">')
    assert result["storedFilename"] == "diagram.svg"


def test_add_media_audio_appends_sound_tag(col):
    fake_note = MagicMock()
    fake_note.keys.return_value = ["Front", "Back"]
    fake_note.__getitem__.return_value = ""
    fake_note.items.return_value = [("Front", ""), ("Back", "")]
    col.get_note.return_value = fake_note
    col.media.write_data.return_value = "word.mp3"

    add_media(101, "Back", "word.mp3", "AAA=")

    fake_note.__setitem__.assert_any_call("Back", " [sound:word.mp3]")


def test_add_media_raises_on_unknown_field(col):
    fake_note = MagicMock()
    fake_note.keys.return_value = ["Front", "Back"]
    col.get_note.return_value = fake_note

    with pytest.raises(ValueError, match="not found"):
        add_media(101, "Nope", "x.png", "AAA=")


def test_add_media_raises_on_unsupported_extension_before_writing(col):
    fake_note = MagicMock()
    fake_note.keys.return_value = ["Front", "Back"]
    col.get_note.return_value = fake_note

    with pytest.raises(ValueError):
        add_media(101, "Front", "evil.exe", "AAA=")

    col.media.write_data.assert_not_called()
