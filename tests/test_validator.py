from pathlib import Path

import pytest

from renameforge.core.models import RenameItem, RenameStatus
from renameforge.core.validator import validate_batch


@pytest.mark.parametrize("name", ["CON.txt", "prn", "bad?.txt", "trailing."])
def test_flags_invalid_portable_names(tmp_path, name):
    item = RenameItem(source_path=tmp_path / "source.txt", target_path=tmp_path / name)
    validated = validate_batch([item])[0]
    assert validated.status == RenameStatus.INVALID


def test_marks_same_target_rows_as_collisions(tmp_path):
    items = [
        RenameItem(source_path=tmp_path / "one.txt", target_path=tmp_path / "same.txt"),
        RenameItem(source_path=tmp_path / "two.txt", target_path=tmp_path / "same.txt"),
    ]
    assert [item.status for item in validate_batch(items)] == [
        RenameStatus.COLLISION,
        RenameStatus.COLLISION,
    ]


def test_existing_target_outside_batch_is_collision(tmp_path):
    outside = tmp_path / "occupied.txt"
    outside.write_text("keep", encoding="utf-8")
    item = RenameItem(source_path=tmp_path / "source.txt", target_path=outside)
    assert validate_batch([item])[0].status == RenameStatus.COLLISION


def test_sources_in_same_batch_allow_cycles(tmp_path):
    first = tmp_path / "one.txt"
    second = tmp_path / "two.txt"
    first.touch()
    second.touch()
    validated = validate_batch(
        [
            RenameItem(source_path=first, target_path=second),
            RenameItem(source_path=second, target_path=first),
        ]
    )
    assert [item.status for item in validated] == [
        RenameStatus.OK,
        RenameStatus.OK,
    ]


def test_unchanged_path_is_not_a_collision(tmp_path):
    path = tmp_path / "same.txt"
    path.touch()
    item = RenameItem(source_path=path, target_path=path)
    assert validate_batch([item])[0].status == RenameStatus.UNCHANGED


def test_marks_unchanged_and_overlong_names(tmp_path):
    unchanged = RenameItem(
        source_path=tmp_path / "same.txt",
        target_path=tmp_path / "same.txt",
    )
    overlong = RenameItem(
        source_path=tmp_path / "source",
        target_path=tmp_path / f"{'a' * 256}.txt",
    )
    assert validate_batch([unchanged])[0].status == RenameStatus.UNCHANGED
    assert validate_batch([overlong])[0].status == RenameStatus.INVALID


def test_rejects_targets_outside_the_source_directory(tmp_path):
    item = RenameItem(
        source_path=tmp_path / "source.txt",
        target_path=tmp_path / "nested" / "target.txt",
    )
    validated = validate_batch([item])[0]
    assert validated.status == RenameStatus.INVALID
    assert "source directory" in validated.message


def test_blocks_a_changing_directory_with_a_selected_descendant(tmp_path):
    directory = tmp_path / "share-folder"
    directory.mkdir()
    child = directory / "inside.txt"
    child.touch()
    rows = validate_batch(
        [
            RenameItem(
                source_path=directory,
                target_path=tmp_path / "renamed-folder",
            ),
            RenameItem(source_path=child, target_path=directory / "renamed.txt"),
        ]
    )

    assert [row.status for row in rows] == [
        RenameStatus.INVALID,
        RenameStatus.INVALID,
    ]
    assert all("descendants" in row.message for row in rows)


def test_unchanged_directory_does_not_block_a_selected_descendant(tmp_path):
    directory = tmp_path / "share-folder"
    directory.mkdir()
    child = directory / "inside.txt"
    child.touch()
    rows = validate_batch(
        [
            RenameItem(source_path=directory, target_path=directory),
            RenameItem(source_path=child, target_path=directory / "renamed.txt"),
        ]
    )

    assert rows[0].status == RenameStatus.UNCHANGED
    assert rows[1].status == RenameStatus.OK