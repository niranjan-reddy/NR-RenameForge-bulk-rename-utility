from datetime import datetime
from pathlib import Path

from renameforge.core.tokens import resolve_template


def test_resolves_filename_parent_extension_and_number(tmp_path):
    source = tmp_path / "albums" / "song.mp3"
    source.parent.mkdir()
    source.write_bytes(b"not an audio file")
    result = resolve_template(
        source,
        "{parent}_{name}_{num:03d}.{ext}",
        num=12,
    )
    assert result == "albums_song_012.mp3"


def test_resolves_dates_and_gracefully_falls_back_for_missing_metadata(tmp_path):
    source = tmp_path / "no_tags.bin"
    source.write_bytes(b"metadata-free")
    result = resolve_template(
        source,
        "{date_mod:%Y}-{date_created:%m}-{exif_date}_{audio_artist}_{audio_title}",
    )
    modified_year = datetime.fromtimestamp(source.stat().st_mtime).strftime("%Y-")
    assert result.startswith(modified_year)
    assert "__" in result


def test_directory_template_uses_full_dotted_directory_name(tmp_path):
    directory = tmp_path / "Release.V1"
    directory.mkdir()

    assert resolve_template(directory, "{name}-{ext}") == "Release.V1-"


def test_unknown_token_is_reported(tmp_path):
    try:
        resolve_template(tmp_path / "file.txt", "{unknown}")
    except ValueError as error:
        assert "Unknown filename token" in str(error)
    else:
        raise AssertionError("Unknown template token should be rejected")