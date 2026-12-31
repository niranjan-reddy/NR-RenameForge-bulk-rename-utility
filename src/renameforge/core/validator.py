"""Portable pre-flight validation for complete rename preview batches."""

from __future__ import annotations

import os
import re
from collections import defaultdict
from pathlib import Path
from typing import Iterable

from renameforge.core.models import RenameItem, RenameStatus

_ILLEGAL_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_WINDOWS_RESERVED_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{number}" for number in range(1, 10)),
    *(f"LPT{number}" for number in range(1, 10)),
}


def _normalized_path(path: Path) -> str:
    return os.path.normcase(os.path.abspath(os.fspath(path)))


def _is_descendant(path: str, parent: str) -> bool:
    try:
        Path(path).relative_to(Path(parent))
    except ValueError:
        return False
    return True


def _invalid_reasons(target: Path) -> list[str]:
    name = target.name
    reasons: list[str] = []
    if not name or name in {".", ".."}:
        return ["Target filename is empty"]
    if _ILLEGAL_FILENAME_CHARS.search(name):
        reasons.append("Target contains a character not allowed in portable filenames")
    if name.endswith((" ", ".")):
        reasons.append("Target cannot end with a space or period")
    stem = Path(name).stem
    if not stem:
        reasons.append("Target filename has an empty stem")
    device_name = name.split(".", 1)[0].rstrip(" .").upper()
    if device_name in _WINDOWS_RESERVED_NAMES:
        reasons.append("Target uses a reserved Windows device name")
    try:
        if len(os.fsencode(name)) > 255:
            reasons.append("Target filename exceeds the 255-byte component limit")
    except UnicodeEncodeError:
        reasons.append("Target filename cannot be encoded for the current filesystem")
    return reasons


def validate_batch(items: Iterable[RenameItem]) -> list[RenameItem]:
    """Return copied rows with status and messages recalculated for the batch.

    Targets that are currently occupied by any source in this same batch are
    allowed, which is essential for swaps and other cyclic renames.
    """
    rows = list(items)
    sources = {_normalized_path(item.source_path) for item in rows}
    targets: dict[str, list[int]] = defaultdict(list)
    for index, item in enumerate(rows):
        targets[_normalized_path(item.target_path)].append(index)

    reasons_by_row: list[list[str]] = []
    for item in rows:
        reasons = _invalid_reasons(item.target_path)
        if _normalized_path(item.source_path.parent) != _normalized_path(
            item.target_path.parent
        ):
            reasons.append("Target must remain in the source directory")
        reasons_by_row.append(reasons)

    moving_directories = [
        (index, _normalized_path(item.source_path))
        for index, item in enumerate(rows)
        if item.selected
        and _normalized_path(item.source_path) != _normalized_path(item.target_path)
        and item.source_path.is_dir()
    ]
    for directory_index, directory_path in moving_directories:
        for descendant_index, item in enumerate(rows):
            if (
                not item.selected
                or descendant_index == directory_index
                or not _is_descendant(
                    _normalized_path(item.source_path), directory_path
                )
            ):
                continue
            message = (
                "Cannot rename a directory and one of its descendants "
                "in the same batch"
            )
            if message not in reasons_by_row[directory_index]:
                reasons_by_row[directory_index].append(message)
            if message not in reasons_by_row[descendant_index]:
                reasons_by_row[descendant_index].append(message)

    collision_by_row: list[list[str]] = [[] for _ in rows]
    for indexes in targets.values():
        if len(indexes) > 1:
            for index in indexes:
                collision_by_row[index].append("Multiple rows target the same path")

    for index, item in enumerate(rows):
        target_key = _normalized_path(item.target_path)
        if target_key not in sources and (
            item.target_path.exists() or item.target_path.is_symlink()
        ):
            collision_by_row[index].append("Target already exists outside this batch")

    validated: list[RenameItem] = []
    for index, item in enumerate(rows):
        reasons = reasons_by_row[index] + collision_by_row[index]
        if reasons_by_row[index]:
            status = RenameStatus.INVALID
        elif collision_by_row[index]:
            status = RenameStatus.COLLISION
        elif _normalized_path(item.source_path) == _normalized_path(item.target_path):
            status = RenameStatus.UNCHANGED
        else:
            status = RenameStatus.OK
        validated.append(
            item.model_copy(
                update={"status": status, "message": "; ".join(reasons)}
            )
        )
    return validated


class RenameValidator:
    """Object-oriented wrapper around :func:`validate_batch`."""

    def validate(self, items: Iterable[RenameItem]) -> list[RenameItem]:
        return validate_batch(items)


validate_items = validate_batch