"""Application configuration and platform-specific data locations."""

from pathlib import Path

from platformdirs import user_data_dir


APP_NAME = "RenameForge"


def get_data_directory() -> Path:
    """Return the per-user RenameForge data directory without creating it."""
    return Path(user_data_dir(APP_NAME))