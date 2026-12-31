"""Integration checks for persisted presets and the headless workflow."""

from pathlib import Path

import renameforge.config as app_config
from renameforge.cli import main as cli_main
from renameforge.config import accept_eula, has_accepted_eula
from renameforge.core.ingest import collect_directories, collect_files
from renameforge.core.journal import UndoJournal
from renameforge.core.rules import FindReplaceRule, InsertAffixRule, serialize_rule
from renameforge.main import main as app_main


def _journal(tmp_path: Path) -> UndoJournal:
    return UndoJournal(tmp_path / "state" / "renameforge.sqlite3")


def _accepted_config(tmp_path: Path) -> Path:
    config_path = tmp_path / "config.json"
    accept_eula(config_path)
    return config_path


def test_eula_resolution_prefers_frozen_bundle_then_source(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.delattr(app_config.sys, "_MEIPASS", raising=False)
    assert app_config.get_eula_path() == Path(__file__).parents[1] / "EULA.md"

    bundled = tmp_path / "renameforge" / "legal" / "EULA.md"
    bundled.parent.mkdir(parents=True)
    bundled.write_text("# Packaged EULA", encoding="utf-8")
    monkeypatch.setattr(app_config.sys, "_MEIPASS", str(tmp_path), raising=False)
    assert app_config.get_eula_path() == bundled

    missing_bundle = tmp_path / "missing-bundle"
    monkeypatch.setattr(
        app_config.sys, "_MEIPASS", str(missing_bundle), raising=False
    )
    assert app_config.get_eula_path() == (
        missing_bundle / "renameforge" / "legal" / "EULA.md"
    )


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
    config_path = _accepted_config(tmp_path)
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
        config_path=config_path,
    ) == 0
    assert original.exists()
    assert "new_photo.jpg" in capsys.readouterr().out

    assert cli_main(
        ["--cli", str(photos), "--preset", "Photo Cleanup", "--apply"],
        journal=journal,
        config_path=config_path,
    ) == 0
    renamed = photos / "new_photo.jpg"
    assert renamed.read_text(encoding="utf-8") == "image bytes"

    assert cli_main(
        ["--cli", "--undo-last"], journal=journal, config_path=config_path
    ) == 0
    assert original.read_text(encoding="utf-8") == "image bytes"
    assert not renamed.exists()


def test_cli_can_rename_a_directory_and_undo_it(tmp_path: Path, capsys) -> None:
    journal = _journal(tmp_path)
    config_path = _accepted_config(tmp_path)
    journal.save_preset(
        "Directory Prefix",
        [
            {
                "enabled": True,
                "rule": serialize_rule(
                    InsertAffixRule(action="prefix", text="new_")
                ),
            }
        ],
    )
    share = tmp_path / "mounted-share"
    original = share / "old-folder"
    original.mkdir(parents=True)
    child = original / "inside.txt"
    child.write_text("content", encoding="utf-8")
    renamed = share / "new_old-folder"

    assert cli_main(
        [
            "--cli",
            "--directories",
            str(original),
            "--preset",
            "Directory Prefix",
            "--dry-run",
        ],
        journal=journal,
        config_path=config_path,
    ) == 0
    assert original.is_dir()
    assert "directory(s) would be renamed" in capsys.readouterr().out

    assert cli_main(
        [
            "--cli",
            "--directories",
            str(original),
            "--preset",
            "Directory Prefix",
            "--apply",
        ],
        journal=journal,
        config_path=config_path,
    ) == 0
    assert (renamed / child.name).read_text(encoding="utf-8") == "content"
    assert not original.exists()

    assert cli_main(
        ["--cli", "--undo-last"], journal=journal, config_path=config_path
    ) == 0
    assert child.read_text(encoding="utf-8") == "content"
    assert not renamed.exists()


def test_cli_blocks_duplicate_destinations(tmp_path: Path, capsys) -> None:
    journal = _journal(tmp_path)
    config_path = _accepted_config(tmp_path)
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
        [str(folder), "--preset", "Same Name", "--apply"],
        journal=journal,
        config_path=config_path,
    )

    assert result == 2
    assert (folder / "first.txt").exists()
    assert (folder / "second.txt").exists()
    assert "COLLISION" in capsys.readouterr().out


def test_cli_requires_explicit_eula_acceptance_and_rechecks_changed_terms(
    tmp_path: Path, capsys
) -> None:
    config_path = tmp_path / "config.json"
    license_path = tmp_path / "EULA.md"
    license_path.write_text("# Terms v1\n", encoding="utf-8")
    journal = _journal(tmp_path)
    config_path.write_text('{"eula_accepted": true}\n', encoding="utf-8")
    assert not has_accepted_eula(config_path, eula_path=license_path)
    config_path.unlink()

    assert cli_main(
        ["--cli", "--undo-last"],
        journal=journal,
        config_path=config_path,
        eula_path=license_path,
    ) == 3
    assert not config_path.exists()
    assert "Terms v1" in capsys.readouterr().out

    assert cli_main(
        ["--cli", "--accept-eula", "--undo-last"],
        journal=journal,
        config_path=config_path,
        eula_path=license_path,
    ) == 1
    assert has_accepted_eula(config_path, eula_path=license_path)

    license_path.write_text("# Terms v2\n", encoding="utf-8")
    assert not has_accepted_eula(config_path, eula_path=license_path)


def test_cli_fails_closed_when_eula_is_missing(tmp_path: Path) -> None:
    config_path = tmp_path / "config.json"
    result = cli_main(
        ["--cli", "--undo-last"],
        journal=_journal(tmp_path),
        config_path=config_path,
        eula_path=tmp_path / "missing.md",
    )

    assert result == 3
    assert not config_path.exists()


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


def test_collect_directories_returns_only_explicit_directory_paths(
    tmp_path: Path,
) -> None:
    parent = tmp_path / "share"
    child = parent / "nested"
    child.mkdir(parents=True)
    (child / "inside.txt").touch()

    assert collect_directories([parent]) == [parent]
    assert collect_directories([child, parent, child]) == [child, parent]


def test_entrypoint_routes_cli_arguments(monkeypatch) -> None:
    import renameforge.cli as cli_module

    routed: list[str] = []

    def fake_cli(arguments: list[str]) -> int:
        routed.extend(arguments)
        return 17

    monkeypatch.setattr(cli_module, "main", fake_cli)

    assert app_main(["--cli", "--apply", "/tmp/photos"]) == 17
    assert routed == ["--apply", "/tmp/photos"]
