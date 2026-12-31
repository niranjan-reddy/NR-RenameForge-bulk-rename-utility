"""Editable Qt rule cards for a composable rename pipeline."""

from __future__ import annotations

from typing import Any, Literal, get_args, get_origin

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from renameforge.core.rules import (
    CaseRule,
    ExtensionRule,
    FindReplaceRule,
    InsertAffixRule,
    RenameRule,
    SequenceRule,
    StripTrimRule,
    TokenTemplateRule,
)


RULE_TYPES: tuple[tuple[str, type[RenameRule]], ...] = (
    ("Extension Rule", ExtensionRule),
    ("Find/Replace", FindReplaceRule),
    ("Sequence Numbering", SequenceRule),
    ("Case", CaseRule),
    ("Token Template", TokenTemplateRule),
    ("Prefix/Suffix", InsertAffixRule),
    ("Strip/Trim", StripTrimRule),
)

RULE_LABELS = {
    "action": "Action",
    "case_sensitive": "Case sensitive",
    "count": "Character count",
    "extension": "Extension",
    "find": "Find",
    "index": "Character index",
    "mode": "Case style",
    "new_extension": "New extension",
    "old_extension": "Only if extension is",
    "padding": "Number padding",
    "position": "Number position",
    "replace": "Replace with",
    "replacement": "Replace with",
    "scope": "Search in",
    "sort_order": "Sort files by",
    "start": "Start at",
    "step": "Increment by",
    "template": "Filename template",
    "text": "Text",
    "token": "Number token",
    "use_regex": "Regular expression",
}


def _title(rule: RenameRule) -> str:
    return next(title for title, rule_type in RULE_TYPES if type(rule) is rule_type)


class RuleCard(QFrame):
    """One editable rule with enabled state and pipeline controls."""

    changed = Signal()
    move_requested = Signal(int)
    delete_requested = Signal()

    def __init__(
        self,
        rule: RenameRule,
        *,
        enabled: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.rule = rule
        self.enabled = enabled
        self._editors: dict[str, QWidget] = {}
        self.setObjectName("ruleCard")
        self.setFrameShape(QFrame.Shape.StyledPanel)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 10, 12, 10)
        header = QHBoxLayout()
        self.enabled_box = QCheckBox(_title(rule))
        self.enabled_box.setChecked(enabled)
        self.enabled_box.toggled.connect(self._set_enabled)
        header.addWidget(self.enabled_box, 1)
        self.up_button = QPushButton("↑")
        self.up_button.setToolTip("Move rule up")
        self.up_button.clicked.connect(lambda: self.move_requested.emit(-1))
        header.addWidget(self.up_button)
        self.down_button = QPushButton("↓")
        self.down_button.setToolTip("Move rule down")
        self.down_button.clicked.connect(lambda: self.move_requested.emit(1))
        header.addWidget(self.down_button)
        self.delete_button = QPushButton("×")
        self.delete_button.setToolTip("Delete rule")
        self.delete_button.clicked.connect(self.delete_requested.emit)
        header.addWidget(self.delete_button)
        outer.addLayout(header)

        self.form = QFormLayout()
        self.form.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow
        )
        for field_name, field in rule.model_fields.items():
            if field_name == "kind":
                continue
            editor = self._make_editor(
                field_name, field.annotation, getattr(rule, field_name)
            )
            self._editors[field_name] = editor
            label = RULE_LABELS.get(
                field_name, field_name.replace("_", " ").title()
            )
            self.form.addRow(label, editor)
        outer.addLayout(self.form)
        self.error_label = QLabel()
        self.error_label.setObjectName("ruleError")
        self.error_label.setWordWrap(True)
        self.error_label.hide()
        outer.addWidget(self.error_label)

    def _make_editor(self, field_name: str, annotation: Any, value: Any) -> QWidget:
        options = get_args(annotation) if get_origin(annotation) is Literal else ()
        if options:
            combo = QComboBox()
            for option in options:
                combo.addItem(str(option), userData=option)
            combo.setCurrentIndex(max(0, combo.findData(value)))
            combo.currentIndexChanged.connect(self._update_rule)
            return combo
        if isinstance(value, bool):
            checkbox = QCheckBox()
            checkbox.setChecked(value)
            checkbox.toggled.connect(self._update_rule)
            return checkbox
        if isinstance(value, int):
            spin = QSpinBox()
            spin.setRange(0, 20 if field_name == "padding" else 1_000_000)
            if field_name in {"start", "step", "index"}:
                spin.setMinimum(-1_000_000)
            spin.setValue(value)
            spin.valueChanged.connect(self._update_rule)
            return spin
        line = QLineEdit("" if value is None else str(value))
        if field_name == "template":
            line.setPlaceholderText("{date_mod:%Y-%m-%d}_{name}")
        line.textChanged.connect(self._update_rule)
        return line

    def _editor_value(self, field_name: str, editor: QWidget) -> Any:
        if isinstance(editor, QComboBox):
            return editor.currentData()
        if isinstance(editor, QCheckBox):
            return editor.isChecked()
        if isinstance(editor, QSpinBox):
            return editor.value()
        if isinstance(editor, QLineEdit):
            value = editor.text()
            field = self.rule.model_fields[field_name]
            if value == "" and type(None) in get_args(field.annotation):
                return None
            return value
        raise TypeError(f"Unsupported rule editor for {field_name}")

    def _update_rule(self, *_args: Any) -> None:
        values = {
            field_name: self._editor_value(field_name, editor)
            for field_name, editor in self._editors.items()
        }
        try:
            self.rule = type(self.rule).model_validate(
                {**self.rule.model_dump(), **values}
            )
        except Exception as error:
            self.error_label.setText(str(error))
            self.error_label.show()
            return
        self.error_label.clear()
        self.error_label.hide()
        self.changed.emit()

    def _set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled
        self.changed.emit()