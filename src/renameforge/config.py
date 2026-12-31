"""Application configuration and platform-specific data locations."""

import hashlib
import json
import os
from pathlib import Path
import sys
from uuid import uuid4

from platformdirs import user_data_dir


APP_NAME = "RenameForge"


def get_data_directory() -> Path:
    """Return the per-user RenameForge data directory without creating it."""
    return Path(user_data_dir(APP_NAME))


def get_config_path() -> Path:
    """Return the path to the per-user JSON application configuration."""
    return get_data_directory() / "config.json"


def get_eula_path() -> Path:
    """Find the canonical EULA in source checkouts and packaged builds."""
    frozen_root = getattr(sys, "_MEIPASS", None)
    if frozen_root is not None:
        return Path(frozen_root) / "renameforge" / "legal" / "EULA.md"
    package_root = Path(__file__).resolve().parent
    bundled_path = package_root / "legal" / "EULA.md"
    source_path = package_root.parents[1] / "EULA.md"
    return next(
        (
            candidate
            for candidate in (bundled_path, source_path)
            if candidate.is_file()
        ),
        source_path,
    )


def read_eula(eula_path: str | Path | None = None) -> bytes:
    """Read the exact bundled agreement bytes, rejecting missing or empty text."""
    path = Path(eula_path) if eula_path is not None else get_eula_path()
    content = path.read_bytes()
    if not content.strip():
        raise ValueError(f"EULA is empty: {path}")
    return content


def has_accepted_eula(
    config_path: str | Path | None = None,
    *,
    eula_path: str | Path | None = None,
) -> bool:
    """Return whether the user accepted the exact current EULA contents."""
    path = Path(config_path) if config_path is not None else get_config_path()
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        digest = hashlib.sha256(read_eula(eula_path)).hexdigest()
    except (OSError, ValueError, json.JSONDecodeError):
        return False
    return isinstance(value, dict) and value.get("eula_sha256") == digest


def accept_eula(
    config_path: str | Path | None = None,
    *,
    eula_path: str | Path | None = None,
    eula_hash: str | None = None,
) -> None:
    """Persist acceptance atomically, tied to the exact agreement bytes shown."""
    path = Path(config_path) if config_path is not None else get_config_path()
    digest = eula_hash or hashlib.sha256(read_eula(eula_path)).hexdigest()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        temporary_path.write_text(
            json.dumps({"eula_sha256": digest}, indent=2) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary_path, path)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()