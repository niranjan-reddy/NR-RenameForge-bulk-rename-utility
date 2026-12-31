"""PySide6 desktop application for previewing and applying rename rules."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Iterable

from PySide6.QtCore import Qt
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QTableView,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from renameforge.config import accept_eula, has_accepted_eula
from renameforge.core.executor import RenameExecutionError, RenameExecutor
from renameforge.core.ingest import collect_directories, collect_files
from renameforge.core.journal import UndoJournal
from renameforge.core.models import RenameItem, RenameStatus
from renameforge.core.rules import (
    CaseRule,
    ExtensionRule,
    FindReplaceRule,
    InsertAffixRule,
    RenameRule,
    Rule,
    SequenceRule,
    StripTrimRule,
    TokenTemplateRule,
    apply_rules_to_paths,
    deserialize_rule,
    serialize_rule,
)
from renameforge.core.validator import validate_batch
from renameforge.desktop.dialogs import AboutDialog, show_eula
from renameforge.desktop.preview_model import PreviewTableModel
from renameforge.desktop.rule_widgets import RULE_TYPES, RuleCard


class MainWindow(QMainWindow):
    """Compose rule editing, pre-flight preview, preset storage and execution."""

    def __init__(
        self,
        paths: Iterable[str | Path] = (),
        *,
        journal: UndoJournal | None = None,
    ) -> None:
        super().__init__()
        self.journal = journal or UndoJournal()
        self.executor = RenameExecutor(self.journal)
        self.sources: list[Path] = []
        self.rule_cards: list[RuleCard] = []
        self._rule_error = ""
        self.setWindowTitle("RenameForge")
        self.setMinimumSize(1080, 680)
        self.setAcceptDrops(True)
        self._build_toolbar()
        self._build_content()
        self._load_stylesheet()
        self._refresh_preset_names()
        self._refresh_undo_button()
        initial_paths = list(paths)
        if initial_paths:
            self.add_paths(initial_paths)

    def _build_toolbar(self) -> None:
        toolbar = QToolBar("Main Toolbar", self)
        toolbar.setMovable(False)
        toolbar.setFloatable(False)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, toolbar)

        add_files = QPushButton("Add Files")
        add_files.clicked.connect(self._choose_files)
        toolbar.addWidget(add_files)
        add_folder = QPushButton("Add Folder")
        add_folder.clicked.connect(self._choose_folder)
        toolbar.addWidget(add_folder)
        add_directory_names = QPushButton("Add Folder Names")
        add_directory_names.setToolTip(
            "Select directories themselves to rename, not their contents"
        )
        add_directory_names.clicked.connect(self._choose_directory_names)
        toolbar.addWidget(add_directory_names)
        self.include_subfolders = QCheckBox("Include Subfolders")
        toolbar.addWidget(self.include_subfolders)
        self.glob_filter = self._toolbar_line_edit("*.jpg;*.png", 150)
        self.glob_filter.setToolTip("Semicolon-separated filename glob patterns")
        toolbar.addWidget(self.glob_filter)
        clear_button = QPushButton("Clear List")
        clear_button.clicked.connect(self.clear_list)
        toolbar.addWidget(clear_button)
        toolbar.addSeparator()

        toolbar.addWidget(QLabel("Preset"))
        self.preset_combo = QComboBox()
        self.preset_combo.setMinimumWidth(170)
        toolbar.addWidget(self.preset_combo)
        load_button = QPushButton("Load")
        load_button.clicked.connect(self.load_selected_preset)
        toolbar.addWidget(load_button)
        save_button = QPushButton("Save")
        save_button.clicked.connect(self.save_preset)
        toolbar.addWidget(save_button)
        toolbar.addSeparator()

        self.undo_button = QPushButton("Undo Last Batch")
        self.undo_button.clicked.connect(self.undo_last_batch)
        toolbar.addWidget(self.undo_button)
        legal_button = QPushButton("Legal / EULA")
        legal_button.clicked.connect(self.show_legal)
        toolbar.addWidget(legal_button)
        about_button = QPushButton("About")
        about_button.clicked.connect(self.show_about)
        toolbar.addWidget(about_button)

    @staticmethod
    def _toolbar_line_edit(text: str, width: int) -> QLineEdit:
        edit = QLineEdit(text)
        edit.setMaximumWidth(width)
        return edit

    def _build_content(self) -> None:
        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(14, 12, 14, 12)
        splitter = QSplitter(Qt.Orientation.Horizontal)

        rules_panel = QWidget()
        rules_layout = QVBoxLayout(rules_panel)
        rules_layout.setContentsMargins(0, 0, 8, 0)
        rules_heading = QLabel("Rule Pipeline")
        rules_heading.setObjectName("dialogHeading")
        rules_layout.addWidget(rules_heading)
        self.rule_scroll = QScrollArea()
        self.rule_scroll.setWidgetResizable(True)
        self.rule_content = QWidget()
        self.rule_layout = QVBoxLayout(self.rule_content)
        self.rule_layout.setContentsMargins(2, 2, 6, 2)
        self.rule_layout.setSpacing(10)
        self.rule_layout.addStretch(1)
        self.rule_scroll.setWidget(self.rule_content)
        rules_layout.addWidget(self.rule_scroll, 1)
        self.add_rule_button = QToolButton()
        self.add_rule_button.setText("+ Add Rule")
        self.add_rule_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.add_rule_button.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self.add_rule_menu = QMenu(self.add_rule_button)
        for title, rule_type in RULE_TYPES:
            action = self.add_rule_menu.addAction(title)
            action.triggered.connect(
                lambda _checked=False, cls=rule_type: self.add_rule(
                    self._default_rule(cls)
                )
            )
        self.add_rule_button.setMenu(self.add_rule_menu)
        rules_layout.addWidget(self.add_rule_button)
        splitter.addWidget(rules_panel)

        preview_panel = QWidget()
        preview_layout = QVBoxLayout(preview_panel)
        preview_layout.setContentsMargins(8, 0, 0, 0)
        preview_top = QHBoxLayout()
        preview_heading = QLabel("Live Preview")
        preview_heading.setObjectName("dialogHeading")
        preview_top.addWidget(preview_heading)
        preview_top.addStretch(1)
        preview_top.addWidget(QLabel("Show"))
        self.filter_combo = QComboBox()
        self.filter_combo.addItems(PreviewTableModel.FILTERS)
        self.filter_combo.currentTextChanged.connect(self._filter_preview)
        preview_top.addWidget(self.filter_combo)
        preview_layout.addLayout(preview_top)

        self.preview_model = PreviewTableModel(self)
        self.preview_model.selection_changed.connect(self._refresh_preview)
        self.preview_table = QTableView()
        self.preview_table.setModel(self.preview_model)
        self.preview_table.setAlternatingRowColors(True)
        self.preview_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.preview_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.preview_table.verticalHeader().setVisible(False)
        self.preview_table.horizontalHeader().setStretchLastSection(True)
        self.preview_table.setColumnWidth(0, 36)
        self.preview_table.setColumnWidth(1, 220)
        self.preview_table.setColumnWidth(2, 220)
        preview_layout.addWidget(self.preview_table, 1)
        splitter.addWidget(preview_panel)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([360, 760])
        layout.addWidget(splitter, 1)

        bottom = QHBoxLayout()
        self.summary_label = QLabel(
            "Total: 0    Will Rename: 0    Collisions: 0    Errors: 0"
        )
        self.summary_label.setObjectName("summaryLabel")
        bottom.addWidget(self.summary_label, 1)
        self.apply_button = QPushButton("Apply Rename (0 items)")
        self.apply_button.setObjectName("primaryButton")
        self.apply_button.clicked.connect(self.apply_rename)
        bottom.addWidget(self.apply_button)
        layout.addLayout(bottom)
        self.setCentralWidget(root)
        self.statusBar().showMessage("Ready — local or mounted filesystem paths")

    def _load_stylesheet(self) -> None:
        path = Path(__file__).with_name("styles.qss")
        try:
            QApplication.instance().setStyleSheet(path.read_text(encoding="utf-8"))
        except (OSError, AttributeError):
            pass

    def _choose_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(self, "Add Files")
        if files:
            self.add_paths(files)

    def _choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Add Folder")
        if folder:
            self.add_paths(
                [folder],
                recursive=self.include_subfolders.isChecked(),
                patterns=self.glob_filter.text(),
            )

    def _choose_directory_names(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Add Folder Name to Rename")
        if folder:
            self.add_directory_names([folder])

    def add_directory_names(self, paths: Iterable[str | Path]) -> None:
        """Add exact directory paths as rename targets without expanding them."""
        try:
            candidates = collect_directories(paths)
        except (OSError, ValueError) as error:
            self.statusBar().showMessage(f"Could not add directory: {error}")
            return
        existing = {str(path).casefold() for path in self.sources}
        self.sources.extend(
            path for path in candidates if str(path).casefold() not in existing
        )
        self.sources.sort(key=lambda item: (item.name.casefold(), str(item)))
        self.statusBar().showMessage(
            f"Added {len(candidates)} directory name(s) to the preview", 5000
        )
        self._refresh_preview()

    def add_paths(
        self,
        paths: Iterable[str | Path],
        *,
        recursive: bool | None = None,
        patterns: str | None = None,
    ) -> None:
        """Add files or expand folders, optionally matching the toolbar filter."""
        if recursive is None:
            recursive = self.include_subfolders.isChecked()
        candidates = collect_files(paths, recursive=recursive, patterns=patterns)
        existing = {str(path).casefold() for path in self.sources}
        self.sources.extend(
            path for path in candidates if str(path).casefold() not in existing
        )
        self.sources.sort(key=lambda item: (item.name.casefold(), str(item)))
        self._refresh_preview()

    def clear_list(self) -> None:
        self.sources.clear()
        self.preview_model.set_items([])
        self._update_summary([])

    def add_rule(self, rule: Rule, *, enabled: bool = True) -> RuleCard:
        card = RuleCard(rule, enabled=enabled, parent=self.rule_content)
        index = len(self.rule_cards)
        self.rule_cards.append(card)
        self.rule_layout.insertWidget(index, card)
        card.changed.connect(self._refresh_preview)
        card.move_requested.connect(
            lambda delta, current=card: self._move_rule(current, delta)
        )
        card.delete_requested.connect(lambda current=card: self._delete_rule(current))
        self._update_rule_buttons()
        self._refresh_preview()
        return card

    @staticmethod
    def _default_rule(rule_type: type[RenameRule]) -> Rule:
        if rule_type is FindReplaceRule:
            return rule_type(find="", replace="")
        if rule_type is CaseRule:
            return rule_type(mode="lowercase")
        if rule_type is TokenTemplateRule:
            return rule_type(template="{name}.{ext}")
        if rule_type is InsertAffixRule:
            return rule_type(action="prefix", text="")
        if rule_type is StripTrimRule:
            return rule_type(action="remove_first", count=1)
        if rule_type is ExtensionRule:
            return rule_type(action="lowercase")
        if rule_type is SequenceRule:
            return rule_type()
        raise TypeError(f"Unsupported rename rule type: {rule_type.__name__}")

    def _delete_rule(self, card: RuleCard) -> None:
        if card not in self.rule_cards:
            return
        self.rule_cards.remove(card)
        self.rule_layout.removeWidget(card)
        card.deleteLater()
        self._update_rule_buttons()
        self._refresh_preview()

    def _move_rule(self, card: RuleCard, delta: int) -> None:
        if card not in self.rule_cards:
            return
        old_index = self.rule_cards.index(card)
        new_index = max(0, min(len(self.rule_cards) - 1, old_index + delta))
        if new_index == old_index:
            return
        self.rule_cards.pop(old_index)
        self.rule_cards.insert(new_index, card)
        self.rule_layout.removeWidget(card)
        self.rule_layout.insertWidget(new_index, card)
        self._update_rule_buttons()
        self._refresh_preview()

    def _update_rule_buttons(self) -> None:
        for index, card in enumerate(self.rule_cards):
            card.up_button.setEnabled(index > 0)
            card.down_button.setEnabled(index < len(self.rule_cards) - 1)

    def _active_rules(self) -> list[Rule]:
        return [card.rule for card in self.rule_cards if card.enabled]

    def _refresh_preview(self, *_args) -> None:
        selection = {
            str(item.source_path): item.selected for item in self.preview_model.items
        }
        try:
            targets = apply_rules_to_paths(self.sources, self._active_rules())
            self._rule_error = ""
            candidates = [
                RenameItem(
                    source_path=source,
                    target_path=target,
                    selected=selection.get(str(source), True),
                )
                for source, target in zip(self.sources, targets)
            ]
        except Exception as error:
            self._rule_error = str(error)
            candidates = [
                RenameItem(
                    source_path=source,
                    target_path=source,
                    status=RenameStatus.INVALID,
                    message=f"Rule error: {error}",
                    selected=selection.get(str(source), True),
                )
                for source in self.sources
            ]

        selected = [item for item in candidates if item.selected]
        validated_selected = validate_batch(selected)
        status_by_source = {str(item.source_path): item for item in validated_selected}
        for item in candidates:
            if self._rule_error:
                item.status = RenameStatus.INVALID
                item.message = f"Rule error: {self._rule_error}"
                continue
            if item.selected:
                validated = status_by_source[str(item.source_path)]
            else:
                validated = validate_batch([item])[0]
            item.status = validated.status
            item.message = validated.message
        self.preview_model.set_items(candidates)
        self._update_summary(candidates)

    def _update_summary(self, items: list[RenameItem]) -> None:
        selected = [item for item in items if item.selected]
        changed_count = sum(item.status == RenameStatus.OK for item in selected)
        collision_count = sum(
            item.status == RenameStatus.COLLISION for item in selected
        )
        invalid_count = sum(
            item.status == RenameStatus.INVALID for item in selected
        )
        self.summary_label.setText(
            f"Total: {len(items)}    Will Rename: {changed_count}    "
            f"Collisions: {collision_count}    Errors: {invalid_count}"
        )
        self.apply_button.setText(f"Apply Rename ({changed_count} items)")
        self.apply_button.setEnabled(
            changed_count > 0
            and collision_count == 0
            and invalid_count == 0
            and not self._rule_error
        )

    def _filter_preview(self, value: str) -> None:
        self.preview_model.set_filter(value)

    def apply_rename(self) -> None:
        selected = self.preview_model.selected_items()
        changed_count = sum(item.status == RenameStatus.OK for item in selected)
        if not changed_count or self._rule_error:
            return
        answer = QMessageBox.question(
            self,
            "Apply Rename",
            f"Rename {changed_count} selected item(s)?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        preset_name = self.preset_combo.currentText().strip() or None
        try:
            self.executor.execute_batch(selected, preset_name=preset_name)
        except RenameExecutionError as error:
            QMessageBox.critical(self, "Rename failed", str(error))
            self._refresh_preview()
            return
        QMessageBox.information(
            self, "Rename complete", f"Renamed {changed_count} item(s)."
        )
        self.sources = [
            item.target_path if item.status == RenameStatus.OK else item.source_path
            for item in selected
        ] + [
            item.source_path
            for item in self.preview_model.items
            if not item.selected
        ]
        self.sources.sort(key=lambda item: (item.name.casefold(), str(item)))
        self._refresh_undo_button()
        self._refresh_preview()

    def _refresh_preset_names(self) -> None:
        current = self.preset_combo.currentText()
        names = self.journal.list_presets()
        self.preset_combo.clear()
        self.preset_combo.addItems(names)
        if current and current in names:
            self.preset_combo.setCurrentText(current)

    def _preset_data(self) -> list[dict[str, object]]:
        return [
            {"enabled": card.enabled, "rule": serialize_rule(card.rule)}
            for card in self.rule_cards
        ]

    def save_preset(self) -> None:
        name, accepted = QInputDialog.getText(
            self, "Save Preset", "Preset name:", text=self.preset_combo.currentText()
        )
        if not accepted:
            return
        try:
            self.journal.save_preset(name, self._preset_data())
        except (ValueError, TypeError) as error:
            QMessageBox.warning(self, "Could not save preset", str(error))
            return
        self._refresh_preset_names()
        self.preset_combo.setCurrentText(name.strip())

    def load_selected_preset(self) -> None:
        name = self.preset_combo.currentText().strip()
        try:
            records = self.journal.load_preset(name)
            if records is None:
                QMessageBox.warning(
                    self, "Preset not found", f"No preset named {name!r} exists."
                )
                return
            loaded: list[tuple[Rule, bool]] = []
            for record in records:
                rule_data = record.get("rule", record)
                if not isinstance(rule_data, dict):
                    raise ValueError("Preset contains malformed rule data")
                loaded.append(
                    (
                        deserialize_rule(rule_data),
                        record.get("enabled", True) is not False,
                    )
                )
        except Exception as error:
            QMessageBox.warning(self, "Could not load preset", str(error))
            return
        self._clear_rules()
        for rule, enabled in loaded:
            self.add_rule(rule, enabled=enabled)
        self._refresh_preview()

    def _clear_rules(self) -> None:
        for card in self.rule_cards:
            self.rule_layout.removeWidget(card)
            card.deleteLater()
        self.rule_cards.clear()

    def _refresh_undo_button(self) -> None:
        batch = self.journal.get_last_batch()
        if batch is None:
            self.undo_button.setText("Undo Last Batch")
            self.undo_button.setEnabled(False)
        else:
            self.undo_button.setText(f"Undo Last Batch ({len(batch.paths)} items)")
            self.undo_button.setEnabled(True)

    def undo_last_batch(self) -> None:
        batch = self.journal.get_last_batch()
        if batch is None:
            self._refresh_undo_button()
            return
        answer = QMessageBox.question(
            self,
            "Undo Last Batch",
            f"Restore the previous names of {len(batch.paths)} item(s)?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.executor.undo_last_batch()
        except RenameExecutionError as error:
            QMessageBox.critical(self, "Undo failed", str(error))
            return
        self.sources = [source for source, _ in batch.paths] + [
            source for source in self.sources
            if source not in {target for _, target in batch.paths}
        ]
        self.sources.sort(key=lambda item: (item.name.casefold(), str(item)))
        self._refresh_undo_button()
        self._refresh_preview()

    def show_legal(self) -> None:
        show_eula(self, acceptance_required=False)

    def show_about(self) -> None:
        AboutDialog(self).exec()

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        paths = [
            url.toLocalFile()
            for url in event.mimeData().urls()
            if url.isLocalFile()
        ]
        if paths:
            self.add_paths(paths)
            event.acceptProposedAction()
            return
        super().dropEvent(event)


def run(paths: Iterable[str | Path] = ()) -> int:
    """Launch the desktop and require EULA acceptance on the first run."""
    application = QApplication.instance() or QApplication(sys.argv[:1])
    application.setApplicationName("RenameForge")
    if not has_accepted_eula():
        if not show_eula(
            acceptance_required=True,
            on_accept=lambda digest: accept_eula(eula_hash=digest),
        ):
            return 0
        if not has_accepted_eula():
            return 1
    window = MainWindow(paths)
    window.show()
    return application.exec()