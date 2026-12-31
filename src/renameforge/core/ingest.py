"""Offline collection of files supplied directly or through directories."""

from __future__ import annotations

import fnmatch
import os
import stat
from pathlib import Path
from typing import Iterable


def collect_files(
    paths: Iterable[str | Path],
    *,
    recursive: bool = False,
    patterns: str | Iterable[str] | None = None,
) -> list[Path]:
    """Return unique file paths from arguments, respecting local glob filters."""
    if patterns is None:
        glob_patterns: list[str] = []
    elif isinstance(patterns, str):
        glob_patterns = [part.strip() for part in patterns.split(";") if part.strip()]
    else:
        glob_patterns = [part.strip() for part in patterns if part.strip()]

    found: dict[str, Path] = {}
    for raw_path in paths:
        path = Path(raw_path).expanduser()
        candidates: Iterable[Path]
        if path.is_file():
            candidates = (path,)
        elif path.is_dir():
            candidates = path.rglob("*") if recursive else path.iterdir()
        else:
            continue
        for candidate in candidates:
            if not candidate.is_file():
                continue
            if glob_patterns and not any(
                fnmatch.fnmatchcase(candidate.name.casefold(), pattern.casefold())
                for pattern in glob_patterns
            ):
                continue
            absolute = candidate.absolute()
            found.setdefault(os.path.normcase(os.fspath(absolute)), absolute)
    return sorted(found.values(), key=lambda item: (item.name.casefold(), str(item)))


def collect_directories(paths: Iterable[str | Path]) -> list[Path]:
    """Return the exact directory arguments without walking their contents."""
    found: dict[str, Path] = {}
    for raw_path in paths:
        path = Path(raw_path).expanduser()
        try:
            mode = path.stat().st_mode
        except OSError as error:
            raise OSError(f"Cannot access directory {path}: {error}") from error
        if not stat.S_ISDIR(mode):
            raise ValueError(f"Not a directory: {path}")
        absolute = path.absolute()
        found.setdefault(os.path.normcase(os.fspath(absolute)), absolute)
    return sorted(found.values(), key=lambda item: (item.name.casefold(), str(item)))