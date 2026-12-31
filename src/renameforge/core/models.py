"""Shared data models for rename previews and execution."""

from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class RenameStatus(StrEnum):
    """Validation status of a row in the rename preview."""

    OK = "OK"
    UNCHANGED = "UNCHANGED"
    COLLISION = "COLLISION"
    INVALID = "INVALID"


class RenameItem(BaseModel):
    """One proposed source-to-destination rename."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    source_path: Path
    target_path: Path
    status: RenameStatus = RenameStatus.OK
    message: str = ""
    selected: bool = True

    @property
    def original_path(self) -> Path:
        """Compatibility-friendly name for the original path."""
        return self.source_path

    @property
    def new_path(self) -> Path:
        """Compatibility-friendly name for the proposed path."""
        return self.target_path


class RenameBatch(BaseModel):
    """A complete preview batch, before it is committed to disk."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    items: list[RenameItem] = Field(default_factory=list)
    preset_name: str | None = None