"""Two-phase atomic batch renames and journal-backed undo."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Iterable, Sequence
from uuid import uuid4

from renameforge.core.journal import UndoJournal
from renameforge.core.models import RenameItem, RenameStatus
from renameforge.core.validator import validate_batch


class RenameExecutionError(RuntimeError):
    """A filesystem rename failed; details include any rollback failures."""


def _unique_temporary_path(original: Path, used: set[Path]) -> Path:
    while True:
        candidate = original.with_name(f".rf_tmp_{uuid4().hex}")
        candidate_available = (
            candidate not in used
            and not candidate.exists()
            and not candidate.is_symlink()
        )
        if candidate_available:
            used.add(candidate)
            return candidate


def _restore_to_originals(
    current_paths: Sequence[Path],
    original_paths: Sequence[Path],
) -> list[str]:
    """Best-effort two-pass restoration after a partially completed move."""
    errors: list[str] = []
    used: set[Path] = set()
    staged: list[tuple[Path, Path, Path]] = []
    for current, original in zip(current_paths, original_paths):
        if not current.exists() and not current.is_symlink():
            errors.append(f"Cannot restore {original}: {current} is missing")
            continue
        temporary = _unique_temporary_path(current, used)
        try:
            os.replace(current, temporary)
            staged.append((current, temporary, original))
        except OSError as error:
            errors.append(f"Could not stage {current} for rollback: {error}")

    for current, temporary, original in staged:
        if original.exists() or original.is_symlink():
            errors.append(f"Cannot restore {original}: destination is occupied")
            continue
        try:
            os.replace(temporary, original)
        except OSError as error:
            errors.append(f"Could not restore {original} from {temporary}: {error}")
            try:
                if temporary.exists() or temporary.is_symlink():
                    os.replace(temporary, current)
            except OSError as recovery_error:
                errors.append(f"Could not recover {current}: {recovery_error}")
    return errors


def _two_phase_move(operations: Sequence[tuple[Path, Path]]) -> None:
    """Move every source aside before placing any destination."""
    if not operations:
        return
    used: set[Path] = set()
    staged: list[tuple[Path, Path]] = []
    try:
        for source, _ in operations:
            temporary = _unique_temporary_path(source, used)
            os.replace(source, temporary)
            staged.append((source, temporary))
    except OSError as error:
        rollback_errors = _restore_to_originals(
            [temporary for _, temporary in staged],
            [source for source, _ in staged],
        )
        detail = (
            f"; rollback issues: {'; '.join(rollback_errors)}"
            if rollback_errors
            else ""
        )
        raise RenameExecutionError(
            f"Could not stage batch rename: {error}{detail}"
        ) from error

    completed: list[Path] = []
    try:
        for (_, target), (_, temporary) in zip(operations, staged):
            if target.exists() or target.is_symlink():
                raise FileExistsError(f"Destination became occupied: {target}")
            os.replace(temporary, target)
            completed.append(target)
    except OSError as error:
        current_paths = completed + [
            temporary for _, temporary in staged[len(completed):]
        ]
        original_paths = [source for source, _ in operations]
        rollback_errors = _restore_to_originals(current_paths, original_paths)
        detail = (
            f"; rollback issues: {'; '.join(rollback_errors)}"
            if rollback_errors
            else ""
        )
        raise RenameExecutionError(
            f"Could not finalize batch rename: {error}{detail}"
        ) from error


class RenameExecutor:
    """Validate, execute, persist, and undo bulk file renames."""

    def __init__(self, journal: UndoJournal | None = None) -> None:
        self.journal = journal or UndoJournal()

    def execute_batch(
        self,
        items: Iterable[RenameItem],
        *,
        preset_name: str | None = None,
    ) -> str:
        selected = [item for item in items if item.selected]
        refused = [
            item for item in selected
            if item.status in {RenameStatus.COLLISION, RenameStatus.INVALID}
        ]
        if refused:
            summary = "; ".join(
                item.message or item.status.value for item in refused
            )
            raise RenameExecutionError(
                f"Batch contains blocked preview rows: {summary}"
            )

        validated = validate_batch(selected)
        blocked = [
            item for item in validated
            if item.status in {RenameStatus.COLLISION, RenameStatus.INVALID}
        ]
        if blocked:
            summary = "; ".join(
                item.message or item.status.value for item in blocked
            )
            raise RenameExecutionError(
                f"Pre-flight validation blocked batch: {summary}"
            )

        operations = [
            (item.source_path, item.target_path)
            for item in validated
            if item.status == RenameStatus.OK
        ]
        if not operations:
            raise RenameExecutionError("The selected batch has no changes to execute")
        for source, _ in operations:
            if not source.exists() and not source.is_symlink():
                raise RenameExecutionError(f"Source does not exist: {source}")

        _two_phase_move(operations)
        try:
            return self.journal.record_batch(operations, preset_name=preset_name)
        except Exception as error:
            rollback_errors = _restore_to_originals(
                [target for _, target in operations],
                [source for source, _ in operations],
            )
            detail = (
                f"; rollback issues: {'; '.join(rollback_errors)}"
                if rollback_errors
                else ""
            )
            raise RenameExecutionError(
                f"Could not journal completed batch: {error}{detail}"
            ) from error

    def undo_last_batch(self) -> str:
        """Restore the newest non-undone journal entry via two-phase moves."""
        batch = self.journal.get_last_batch()
        if batch is None:
            raise RenameExecutionError("There is no completed batch to undo")
        operations = [
            (new_path, old_path) for old_path, new_path in batch.paths
        ]
        if not operations:
            raise RenameExecutionError(
                f"Batch {batch.batch_id} contains no file mappings"
            )

        source_keys = {
            os.path.normcase(os.path.abspath(source))
            for source, _ in operations
        }
        target_keys: set[str] = set()
        for source, target in operations:
            if not source.exists() and not source.is_symlink():
                raise RenameExecutionError(
                    f"Cannot undo; renamed path is missing: {source}"
                )
            key = os.path.normcase(os.path.abspath(target))
            if key in target_keys:
                raise RenameExecutionError(
                    f"Cannot undo; duplicate original path: {target}"
                )
            target_keys.add(key)
            target_is_occupied = target.exists() or target.is_symlink()
            if key not in source_keys and target_is_occupied:
                raise RenameExecutionError(
                    f"Cannot undo; original path is occupied: {target}"
                )

        _two_phase_move(operations)
        try:
            self.journal.mark_undone(batch.batch_id)
        except Exception as error:
            rollback_errors = _restore_to_originals(
                [target for _, target in operations],
                [source for source, _ in operations],
            )
            detail = (
                f"; rollback issues: {'; '.join(rollback_errors)}"
                if rollback_errors
                else ""
            )
            raise RenameExecutionError(
                f"Could not mark batch undone: {error}{detail}"
            ) from error
        return batch.batch_id


def execute_batch(
    items: Iterable[RenameItem],
    *,
    preset_name: str | None = None,
    journal: UndoJournal | None = None,
) -> str:
    """Convenience function to execute a batch with a default journal."""
    return RenameExecutor(journal).execute_batch(items, preset_name=preset_name)


def undo_last_batch(journal: UndoJournal | None = None) -> str:
    """Convenience function to undo the most recently recorded batch."""
    return RenameExecutor(journal).undo_last_batch()