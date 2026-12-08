from unittest.mock import MagicMock

import pytest

from tools.media import add_media, create_image_occlusion_note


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


class TestCreateImageOcclusionNote:
    def test_builds_occlusions_string_and_creates_note(self, col):
        col.models.by_name.return_value = {"id": 99, "name": "Image Occlusion"}

        result = create_image_occlusion_note(
            "diagram.png",
            "AAA=",
            shapes=[
                {"shape": "rect", "ordinals": [1], "properties": {"left": "10", "top": "20", "width": "30", "height": "40"}},
            ],
            header="Topology",
        )

        col.add_image_occlusion_notetype.assert_called_once()
        col.models.by_name.assert_called_once_with("Image Occlusion")
        call = col.add_image_occlusion_note.call_args.kwargs
        assert call["notetype_id"] == 99
        assert call["occlusions"] == (
            "{{c1::image-occlusion:rect:left=10:top=20:width=30:height=40}}"
        )
        assert call["header"] == "Topology"
        assert result == {"shapeCount": 1}

    def test_escapes_colons_in_property_values(self, col):
        col.models.by_name.return_value = {"id": 1}

        create_image_occlusion_note(
            "x.png", "AAA=",
            shapes=[{"shape": "text", "ordinals": [1], "properties": {"text": "a:b"}}],
        )

        occlusions = col.add_image_occlusion_note.call_args.kwargs["occlusions"]
        assert occlusions == "{{c1::image-occlusion:text:text=a\\:b}}"

    def test_multiple_ordinals_joined_with_comma(self, col):
        col.models.by_name.return_value = {"id": 1}

        create_image_occlusion_note(
            "x.png", "AAA=",
            shapes=[{"shape": "rect", "ordinals": [1, 2], "properties": {}}],
        )

        occlusions = col.add_image_occlusion_note.call_args.kwargs["occlusions"]
        assert occlusions == "{{c1,2::image-occlusion:rect}}"

    def test_raises_on_unknown_shape(self, col):
        with pytest.raises(ValueError, match="Unknown shape"):
            create_image_occlusion_note(
                "x.png", "AAA=",
                shapes=[{"shape": "star", "ordinals": [1], "properties": {}}],
            )

    def test_raises_when_no_shapes(self, col):
        with pytest.raises(ValueError, match="At least one shape"):
            create_image_occlusion_note("x.png", "AAA=", shapes=[])

    def test_raises_on_non_image_extension(self, col):
        with pytest.raises(ValueError, match="Unsupported file extension"):
            create_image_occlusion_note(
                "x.mp3", "AAA=",
                shapes=[{"shape": "rect", "ordinals": [1], "properties": {}}],
            )

    def test_raises_when_notetype_unavailable(self, col):
        col.models.by_name.return_value = None

        with pytest.raises(ValueError, match="Image Occlusion note type"):
            create_image_occlusion_note(
                "x.png", "AAA=",
                shapes=[{"shape": "rect", "ordinals": [1], "properties": {}}],
            )

    def test_cleans_up_temp_file(self, col):
        import os
        col.models.by_name.return_value = {"id": 1}
        captured = {}
        def _capture(**kwargs):
            captured["path"] = kwargs["image_path"]
            assert os.path.exists(kwargs["image_path"])
        col.add_image_occlusion_note.side_effect = _capture

        create_image_occlusion_note(
            "x.png", "AAA=",
            shapes=[{"shape": "rect", "ordinals": [1], "properties": {}}],
        )

        assert not os.path.exists(captured["path"])
