"""Offline filename token resolution with graceful metadata fallbacks."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from string import Formatter


def _file_datetime(path: Path, attribute: str) -> datetime | None:
    try:
        stat_result = path.stat()
        timestamp = getattr(stat_result, attribute, None)
        if timestamp is None and attribute == "st_birthtime":
            timestamp = stat_result.st_ctime
        if timestamp is None:
            return None
        return datetime.fromtimestamp(timestamp)
    except (OSError, OverflowError, ValueError):
        return None


def _exif_datetime(path: Path) -> datetime | None:
    try:
        from PIL import Image

        with Image.open(path) as image:
            exif = image.getexif()
            raw_value = exif.get(36867) or exif.get(36868) or exif.get(306)
        if not raw_value:
            return None
        return datetime.strptime(str(raw_value), "%Y:%m:%d %H:%M:%S")
    except Exception:
        return None


def _audio_tags(path: Path) -> tuple[str, str]:
    try:
        from mutagen import File as MutagenFile

        audio = MutagenFile(path, easy=True)
        if audio is None or audio.tags is None:
            return "", ""
        artist = audio.tags.get("artist", [""])
        title = audio.tags.get("title", [""])
        return str(artist[0]) if artist else "", str(title[0]) if title else ""
    except Exception:
        return "", ""


def resolve_template(
    path: Path,
    template: str,
    *,
    num: int = 1,
    name: str | None = None,
    is_directory: bool | None = None,
) -> str:
    """Expand supported tokens for ``path`` without making network calls.

    ``{ext}`` is the extension without its leading dot. Date tokens accept
    ``strftime`` formats; ``{num:03d}`` uses Python's integer format syntax.
    Missing optional metadata resolves to an empty string.
    """
    modified = _file_datetime(path, "st_mtime")
    created = _file_datetime(path, "st_birthtime")
    exif_date = _exif_datetime(path)
    audio_artist, audio_title = _audio_tags(path)
    current_name = Path(name) if name is not None else path
    if is_directory is None:
        is_directory = path.is_dir()
    extension = "" if is_directory else current_name.suffix
    values = {
        "name": current_name.name if is_directory else current_name.stem,
        "ext": extension[1:] if extension.startswith(".") else extension,
        "parent": path.parent.name,
        "date_mod": modified,
        "date_created": created,
        "exif_date": exif_date,
        "audio_artist": audio_artist,
        "audio_title": audio_title,
        "num": num,
    }

    pieces: list[str] = []
    try:
        for literal, field_name, format_spec, conversion in Formatter().parse(template):
            pieces.append(literal)
            if field_name is None:
                continue
            if conversion:
                raise ValueError("Template token conversions are not supported")
            if field_name not in values:
                raise ValueError(f"Unknown filename token: {field_name}")
            value = values[field_name]
            if isinstance(value, datetime):
                formatted_date = value.strftime(format_spec or "%Y-%m-%d")
                pieces.append(formatted_date)
            elif value is None:
                pieces.append("")
            elif field_name == "num":
                pieces.append(format(value, format_spec) if format_spec else str(value))
            elif format_spec:
                pieces.append(format(value, format_spec))
            else:
                pieces.append(str(value))
    except (KeyError, ValueError) as error:
        raise ValueError(f"Invalid filename template: {error}") from error
    return "".join(pieces)


def sanitize_token_value(value: str) -> str:
    """Replace path separators and filename-reserved punctuation in metadata."""
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value)