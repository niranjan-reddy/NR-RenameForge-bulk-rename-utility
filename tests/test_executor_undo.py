from pathlib import Path

import pytest

from renameforge.core.executor import RenameExecutionError, RenameExecutor
from renameforge.core.journal import UndoJournal
from renameforge.core.models import RenameItem, RenameStatus


def _item(source: Path, target: Path) -> RenameItem:
    return RenameItem(source_path=source, target_path=target)


def test_two_phase_executor_handles_cyclic_renames_and_undo(tmp_path):
    first = tmp_path / "one.txt"
    second = tmp_path / "two.txt"
    first.write_text("one", encoding="utf-8")
    second.write_text("two", encoding="utf-8")
    journal = UndoJournal(tmp_path / "journal.sqlite3")
    executor = RenameExecutor(journal)

    batch_id = executor.execute_batch(
        [_item(first, second), _item(second, first)],
        preset_name="swap",
    )

    assert batch_id
    assert first.read_text(encoding="utf-8") == "two"
    assert second.read_text(encoding="utf-8") == "one"
    assert journal.get_last_batch().preset_name == "swap"
    assert executor.undo_last_batch() == batch_id
    assert first.read_text(encoding="utf-8") == "one"
    assert second.read_text(encoding="utf-8") == "two"
    assert journal.get_last_batch() is None


def test_two_phase_executor_swaps_directories_and_undoes_them(tmp_path):
    first = tmp_path / "one"
    second = tmp_path / "two"
    first.mkdir()
    second.mkdir()
    (first / "contents.txt").write_text("one", encoding="utf-8")
    (second / "contents.txt").write_text("two", encoding="utf-8")
    executor = RenameExecutor(UndoJournal(tmp_path / "journal.sqlite3"))

    batch_id = executor.execute_batch([_item(first, second), _item(second, first)])

    assert (first / "contents.txt").read_text(encoding="utf-8") == "two"
    assert (second / "contents.txt").read_text(encoding="utf-8") == "one"
    assert executor.undo_last_batch() == batch_id
    assert (first / "contents.txt").read_text(encoding="utf-8") == "one"
    assert (second / "contents.txt").read_text(encoding="utf-8") == "two"


@pytest.mark.parametrize("phase", ["staging", "finalization"])
def test_network_directory_failure_restores_original_paths(
    tmp_path, monkeypatch, phase
):
    first = tmp_path / "one"
    second = tmp_path / "two"
    first.mkdir()
    second.mkdir()
    (first / "contents.txt").write_text("one", encoding="utf-8")
    (second / "contents.txt").write_text("two", encoding="utf-8")
    real_replace = __import__("os").replace
    failed = False

    def replace_once(source, target):
        nonlocal failed
        source_path = Path(source)
        target_path = Path(target)
        should_fail = (
            phase == "staging"
            and source_path == second
            and target_path.name.startswith(".rf_tmp_")
        ) or (
            phase == "finalization"
            and source_path.name.startswith(".rf_tmp_")
            and target_path == second
        )
        if should_fail and not failed:
            failed = True
            raise OSError("simulated network disconnect")
        return real_replace(source, target)

    monkeypatch.setattr("renameforge.core.executor.os.replace", replace_once)
    executor = RenameExecutor(UndoJournal(tmp_path / "journal.sqlite3"))

    with pytest.raises(RenameExecutionError, match="simulated network disconnect"):
        executor.execute_batch([_item(first, second), _item(second, first)])

    assert failed
    assert (first / "contents.txt").read_text(encoding="utf-8") == "one"
    assert (second / "contents.txt").read_text(encoding="utf-8") == "two"
    assert not list(tmp_path.glob(".rf_tmp_*"))


def test_executor_refuses_collision_status(tmp_path):
    source = tmp_path / "source.txt"
    source.write_text("content", encoding="utf-8")
    item = _item(source, tmp_path / "target.txt").model_copy(
        update={"status": RenameStatus.COLLISION, "message": "blocked"}
    )
    executor = RenameExecutor(UndoJournal(tmp_path / "journal.sqlite3"))
    with pytest.raises(RenameExecutionError, match="blocked preview"):
        executor.execute_batch([item])
    assert source.exists()


def test_executor_refuses_existing_collision_before_writing(tmp_path):
    source = tmp_path / "source.txt"
    target = tmp_path / "target.txt"
    source.write_text("source", encoding="utf-8")
    target.write_text("target", encoding="utf-8")
    executor = RenameExecutor(UndoJournal(tmp_path / "journal.sqlite3"))
    with pytest.raises(RenameExecutionError, match="Pre-flight validation"):
        executor.execute_batch([_item(source, target)])
    assert source.read_text(encoding="utf-8") == "source"
    assert target.read_text(encoding="utf-8") == "target"


def test_failed_finalization_rolls_every_source_back(tmp_path, monkeypatch):
    one = tmp_path / "one.txt"
    two = tmp_path / "two.txt"
    one.write_text("one", encoding="utf-8")
    two.write_text("two", encoding="utf-8")
    real_replace = __import__("os").replace
    failed = False

    def replace_once(source, target):
        nonlocal failed
        should_fail = (
            Path(target) == two
            and Path(source).name.startswith(".rf_tmp_")
            and not failed
        )
        if should_fail:
            failed = True
            raise OSError("simulated finalization fault")
        return real_replace(source, target)

    monkeypatch.setattr("renameforge.core.executor.os.replace", replace_once)
    executor = RenameExecutor(UndoJournal(tmp_path / "journal.sqlite3"))
    with pytest.raises(RenameExecutionError, match="Could not finalize"):
        executor.execute_batch([_item(one, two), _item(two, one)])
    assert one.read_text(encoding="utf-8") == "one"
    assert two.read_text(encoding="utf-8") == "two"
    assert not list(tmp_path.glob(".rf_tmp_*"))


def test_undo_refuses_if_original_name_was_reused(tmp_path):
    source = tmp_path / "before.txt"
    target = tmp_path / "after.txt"
    source.write_text("content", encoding="utf-8")
    journal = UndoJournal(tmp_path / "journal.sqlite3")
    executor = RenameExecutor(journal)
    executor.execute_batch([_item(source, target)])
    source.write_text("new occupant", encoding="utf-8")
    with pytest.raises(RenameExecutionError, match="occupied"):
        executor.undo_last_batch()
    assert target.read_text(encoding="utf-8") == "content"
    assert source.read_text(encoding="utf-8") == "new occupant"