"""Application configuration and platform-specific data locations."""

import json
import os
from pathlib import Path
from uuid import uuid4

from platformdirs import user_data_dir


APP_NAME = "RenameForge"


def get_data_directory() -> Path:
    """Return the per-user RenameForge data directory without creating it."""
    return Path(user_data_dir(APP_NAME))


def get_config_path() -> Path:
    """Return the path to the per-user JSON application configuration."""
    return get_data_directory() / "config.json"


def has_accepted_eula(config_path: str | Path | None = None) -> bool:
    """Return whether the user explicitly accepted the current EULA."""
    path = Path(config_path) if config_path is not None else get_config_path()
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    return isinstance(value, dict) and value.get("eula_accepted") is True


def accept_eula(config_path: str | Path | None = None) -> None:
    """Persist EULA acceptance atomically in the application config file."""
    path = Path(config_path) if config_path is not None else get_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        temporary_path.write_text(
            json.dumps({"eula_accepted": True}, indent=2) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary_path, path)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()