"""Integration checks for persisted presets and the headless workflow."""

from pathlib import Path

from renameforge.cli import main as cli_main
from renameforge.core.ingest import collect_files
from renameforge.core.journal import UndoJournal
from renameforge.core.rules import FindReplaceRule, serialize_rule
from renameforge.main import main as app_main


def _journal(tmp_path: Path) -> UndoJournal:
    return UndoJournal(tmp_path / "state" / "renameforge.sqlite3")


def test_preset_round_trip(tmp_path: Path) -> None:
    journal = _journal(tmp_path)
    preset = [
        {
            "enabled": True,
            "rule": serialize_rule(FindReplaceRule(find="old", replace="new")),
        },
        {
            "enabled": False,
            "rule": serialize_rule(FindReplaceRule(find="x", replace="y")),
        },
    ]

    journal.save_preset(" Photo Cleanup ", preset)

    assert journal.list_presets() == ["Photo Cleanup"]
    assert journal.load_preset("photo cleanup") == preset


def test_cli_dry_run_apply_and_undo(tmp_path: Path, capsys) -> None:
    journal = _journal(tmp_path)
    journal.save_preset(
        "Photo Cleanup",
        [
            {
                "enabled": True,
                "rule": serialize_rule(
                    FindReplaceRule(find="old", replace="new")
                ),
            }
        ],
    )
    photos = tmp_path / "photos"
    photos.mkdir()
    original = photos / "old_photo.jpg"
    original.write_text("image bytes", encoding="utf-8")

    assert cli_main(
        ["--cli", str(photos), "--preset", "Photo Cleanup", "--dry-run"],
        journal=journal,
    ) == 0
    assert original.exists()
    assert "new_photo.jpg" in capsys.readouterr().out

    assert cli_main(
        ["--cli", str(photos), "--preset", "Photo Cleanup", "--apply"],
        journal=journal,
    ) == 0
    renamed = photos / "new_photo.jpg"
    assert renamed.read_text(encoding="utf-8") == "image bytes"

    assert cli_main(["--cli", "--undo-last"], journal=journal) == 0
    assert original.read_text(encoding="utf-8") == "image bytes"
    assert not renamed.exists()


def test_cli_blocks_duplicate_destinations(tmp_path: Path, capsys) -> None:
    journal = _journal(tmp_path)
    journal.save_preset(
        "Same Name",
        [
            {
                "enabled": True,
                "rule": {"kind": "token_template", "template": "same.{ext}"},
            }
        ],
    )
    folder = tmp_path / "files"
    folder.mkdir()
    (folder / "first.txt").write_text("1", encoding="utf-8")
    (folder / "second.txt").write_text("2", encoding="utf-8")

    result = cli_main(
        [str(folder), "--preset", "Same Name", "--apply"], journal=journal
    )

    assert result == 2
    assert (folder / "first.txt").exists()
    assert (folder / "second.txt").exists()
    assert "COLLISION" in capsys.readouterr().out


def test_collect_files_globs_and_recursion(tmp_path: Path) -> None:
    (tmp_path / "photo.jpg").touch()
    (tmp_path / "readme.txt").touch()
    nested = tmp_path / "nested"
    nested.mkdir()
    (nested / "cover.png").touch()

    direct_files = collect_files([tmp_path], patterns="*.jpg;*.png")
    recursive_files = collect_files(
        [tmp_path], recursive=True, patterns="*.jpg;*.png"
    )
    assert [path.name for path in direct_files] == ["photo.jpg"]
    assert [path.name for path in recursive_files] == ["cover.png", "photo.jpg"]


def test_entrypoint_routes_cli_arguments(monkeypatch) -> None:
    import renameforge.cli as cli_module

    routed: list[str] = []

    def fake_cli(arguments: list[str]) -> int:
        routed.extend(arguments)
        return 17

    monkeypatch.setattr(cli_module, "main", fake_cli)

    assert app_main(["--cli", "--apply", "/tmp/photos"]) == 17
    assert routed == ["--apply", "/tmp/photos"]
