"""Offscreen checks for Qt preview selection, rule cards, and EULA gating."""

import hashlib
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QPushButton

from renameforge.config import accept_eula, has_accepted_eula
from renameforge.core.journal import UndoJournal
from renameforge.core.rules import FindReplaceRule, TokenTemplateRule
from renameforge.desktop.dialogs import show_eula
from renameforge.desktop.main_window import MainWindow


@pytest.fixture
def qapp() -> QApplication:
    return QApplication.instance() or QApplication([])


def test_preview_selection_revalidates_duplicate_targets(
    tmp_path: Path, qapp: QApplication
) -> None:
    (tmp_path / "first.txt").write_text("one", encoding="utf-8")
    (tmp_path / "second.txt").write_text("two", encoding="utf-8")
    window = MainWindow([tmp_path], journal=UndoJournal(":memory:"))
    window.add_rule(TokenTemplateRule(template="same.{ext}"))

    assert [item.status.value for item in window.preview_model.items] == [
        "COLLISION",
        "COLLISION",
    ]
    assert not window.apply_button.isEnabled()

    window.preview_model.setData(
        window.preview_model.index(1, 0),
        Qt.CheckState.Unchecked,
        Qt.ItemDataRole.CheckStateRole,
    )

    assert len(window.preview_model.selected_items()) == 1
    assert window.preview_model.items[0].status.value == "OK"
    assert window.apply_button.isEnabled()
    window.close()


def test_rule_card_updates_the_composed_rule(qapp: QApplication) -> None:
    window = MainWindow(journal=UndoJournal(":memory:"))
    card = window.add_rule(FindReplaceRule(find="old", replace="new"))

    card._editors["find"].setText("before")

    assert card.rule.find == "before"
    card.enabled_box.setChecked(False)
    assert not card.enabled
    assert window._active_rules() == []
    window.close()


def test_add_folder_names_selects_directory_and_reports_invalid_paths(
    tmp_path: Path, qapp: QApplication
) -> None:
    directory = tmp_path / "share-folder"
    directory.mkdir()
    child = directory / "inside.txt"
    child.touch()
    window = MainWindow(journal=UndoJournal(":memory:"))

    window.add_directory_names([directory])

    assert window.sources == [directory]
    assert window.preview_model.items[0].source_path == directory
    assert window.preview_model.data(window.preview_model.index(0, 3)) == "—"
    window.add_paths([child])
    window.add_rule(FindReplaceRule(find="folder", replace="renamed"))
    assert all(item.status.value == "INVALID" for item in window.preview_model.items)
    assert not window.apply_button.isEnabled()

    window.add_directory_names([tmp_path / "missing-share"])
    assert "Could not add directory" in window.statusBar().currentMessage()
    window.close()


def test_first_run_eula_requires_explicit_acceptance(
    tmp_path: Path, qapp: QApplication
) -> None:
    config_path = tmp_path / "config.json"
    assert not has_accepted_eula(config_path)
    accept_eula(config_path)
    assert has_accepted_eula(config_path)

    license_path = tmp_path / "EULA.md"
    license_path.write_text("# Test license\nAccept to continue.", encoding="utf-8")

    def accept_modal() -> None:
        dialog = QApplication.activeModalWidget()
        assert dialog is not None
        button = dialog.findChild(QPushButton, "primaryButton")
        assert button is not None
        button.click()

    QTimer.singleShot(0, accept_modal)
    displayed_hashes: list[str] = []
    assert show_eula(
        acceptance_required=True,
        path=license_path,
        on_accept=displayed_hashes.append,
    )
    expected_hash = hashlib.sha256(license_path.read_bytes()).hexdigest()
    assert displayed_hashes == [expected_hash]