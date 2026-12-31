"""SQLite-backed persistent journal of completed rename batches."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Iterator
from uuid import uuid4

from platformdirs import user_data_dir


@dataclass(frozen=True)
class BatchRecord:
    batch_id: str
    timestamp: str
    preset_name: str | None
    paths: tuple[tuple[Path, Path], ...]


class UndoJournal:
    """Store completed rename mappings using a WAL-mode SQLite database."""

    def __init__(self, database_path: str | Path | None = None) -> None:
        if database_path is None:
            directory = Path(user_data_dir("RenameForge"))
            directory.mkdir(parents=True, exist_ok=True)
            self.database_path = directory / "renameforge.sqlite3"
        else:
            self.database_path = Path(database_path)
            if str(database_path) != ":memory:":
                self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._database = str(self.database_path)
        self._memory_connection = (
            sqlite3.connect(":memory:") if self._database == ":memory:" else None
        )
        if self._memory_connection is not None:
            self._memory_connection.row_factory = sqlite3.Row
        self._initialize()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = self._memory_connection
        owns_connection = connection is None
        if connection is None:
            connection = sqlite3.connect(self._database, timeout=30)
            connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA foreign_keys=ON")
        try:
            with connection:
                yield connection
        finally:
            if owns_connection:
                connection.close()

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS batches (
                    batch_id TEXT PRIMARY KEY,
                    timestamp TEXT NOT NULL,
                    preset_name TEXT,
                    undone_at TEXT
                );
                CREATE TABLE IF NOT EXISTS batch_items (
                    batch_id TEXT NOT NULL REFERENCES batches(batch_id),
                    position INTEGER NOT NULL,
                    old_path TEXT NOT NULL,
                    new_path TEXT NOT NULL,
                    PRIMARY KEY (batch_id, position)
                );
                CREATE TABLE IF NOT EXISTS presets (
                    name TEXT PRIMARY KEY COLLATE NOCASE,
                    rules_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )

    def save_preset(self, name: str, rules: list[dict[str, object]]) -> None:
        """Create or replace a named, JSON-serializable rule preset."""
        normalized_name = name.strip()
        if not normalized_name:
            raise ValueError("Preset name cannot be empty")
        rules_json = json.dumps(rules, ensure_ascii=False)
        timestamp = datetime.now(timezone.utc).isoformat()
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO presets (name, rules_json, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(name) DO UPDATE SET "
                "rules_json = excluded.rules_json, updated_at = excluded.updated_at",
                (normalized_name, rules_json, timestamp),
            )

    def load_preset(self, name: str) -> list[dict[str, object]] | None:
        """Load a preset by name, returning ``None`` when it does not exist."""
        with self._connect() as connection:
            row = connection.execute(
                "SELECT rules_json FROM presets WHERE name = ? COLLATE NOCASE",
                (name.strip(),),
            ).fetchone()
        if row is None:
            return None
        data = json.loads(row["rules_json"])
        if not isinstance(data, list) or not all(
            isinstance(entry, dict) for entry in data
        ):
            raise ValueError(f"Preset {name!r} contains invalid rule data")
        return data

    def list_presets(self) -> list[str]:
        """Return saved preset names in case-insensitive alphabetical order."""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT name FROM presets ORDER BY name COLLATE NOCASE"
            ).fetchall()
        return [row["name"] for row in rows]

    def record_batch(
        self,
        paths: Iterable[tuple[Path, Path]],
        *,
        preset_name: str | None = None,
    ) -> str:
        """Persist a successfully completed batch and return its identifier."""
        batch_id = uuid4().hex
        timestamp = datetime.now(timezone.utc).isoformat()
        mappings = [(str(old), str(new)) for old, new in paths]
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO batches (batch_id, timestamp, preset_name) "
                "VALUES (?, ?, ?)",
                (batch_id, timestamp, preset_name),
            )
            connection.executemany(
                "INSERT INTO batch_items (batch_id, position, old_path, new_path) "
                "VALUES (?, ?, ?, ?)",
                [
                    (batch_id, index, old, new)
                    for index, (old, new) in enumerate(mappings)
                ],
            )
        return batch_id

    def get_last_batch(self) -> BatchRecord | None:
        """Return the newest batch that has not already been undone."""
        with self._connect() as connection:
            batch = connection.execute(
                "SELECT batch_id, timestamp, preset_name FROM batches "
                "WHERE undone_at IS NULL ORDER BY rowid DESC LIMIT 1"
            ).fetchone()
            if batch is None:
                return None
            rows = connection.execute(
                "SELECT old_path, new_path FROM batch_items "
                "WHERE batch_id = ? ORDER BY position",
                (batch["batch_id"],),
            ).fetchall()
        return BatchRecord(
            batch_id=batch["batch_id"],
            timestamp=batch["timestamp"],
            preset_name=batch["preset_name"],
            paths=tuple((Path(row["old_path"]), Path(row["new_path"])) for row in rows),
        )

    def mark_undone(self, batch_id: str) -> None:
        """Mark a batch undone after its files have been restored."""
        timestamp = datetime.now(timezone.utc).isoformat()
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE batches SET undone_at = ? WHERE batch_id = ? "
                "AND undone_at IS NULL",
                (timestamp, batch_id),
            )
            if cursor.rowcount != 1:
                raise ValueError(f"Batch {batch_id} is missing or already undone")

    def undo_last_batch(self) -> str:
        """Revert the newest completed batch through the safe executor."""
        from renameforge.core.executor import RenameExecutor

        return RenameExecutor(journal=self).undo_last_batch()


def get_default_journal_path() -> Path:
    """Return the platform-specific RenameForge database path."""
    return Path(user_data_dir("RenameForge")) / "renameforge.sqlite3"