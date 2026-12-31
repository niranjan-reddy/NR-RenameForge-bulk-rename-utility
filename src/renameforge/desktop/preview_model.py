"""High-performance Qt model for a validated rename preview."""

from __future__ import annotations

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont

from renameforge.core.models import RenameItem, RenameStatus


class PreviewTableModel(QAbstractTableModel):
    """Display preview rows and expose their selected state as checkboxes."""

    selection_changed = Signal()

    HEADERS = ("", "Original Name", "New Name", "Extension", "Subfolder", "Status")
    FILTERS = ("All", "Changed Only", "Errors/Collisions")

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._items: list[RenameItem] = []
        self._directory_paths: set[Path] = set()
        self._visible_rows: list[int] = []
        self._filter = "All"

    @property
    def items(self) -> list[RenameItem]:
        return list(self._items)

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._visible_rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.HEADERS)

    def headerData(
        self,
        section: int,
        orientation: Qt.Orientation,
        role=Qt.ItemDataRole.DisplayRole,
    ):
        if (
            role == Qt.ItemDataRole.DisplayRole
            and orientation == Qt.Orientation.Horizontal
        ):
            return self.HEADERS[section]
        return None

    def _item_for_row(self, row: int) -> RenameItem:
        return self._items[self._visible_rows[row]]

    def data(self, index: QModelIndex, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not (0 <= index.row() < len(self._visible_rows)):
            return None
        item = self._item_for_row(index.row())
        column = index.column()
        if role == Qt.ItemDataRole.CheckStateRole and column == 0:
            return Qt.CheckState.Checked if item.selected else Qt.CheckState.Unchecked
        if role == Qt.ItemDataRole.DisplayRole:
            values = (
                "",
                item.source_path.name,
                item.target_path.name,
                (
                    "—"
                    if item.source_path in self._directory_paths
                    else item.target_path.suffix or "—"
                ),
                item.source_path.parent.name or str(item.source_path.parent),
                self._status_label(item.status),
            )
            return values[column]
        if role == Qt.ItemDataRole.ForegroundRole:
            if item.status == RenameStatus.INVALID:
                return QBrush(QColor("#ff7b72"))
            if item.status == RenameStatus.COLLISION:
                return QBrush(QColor("#e3b341"))
            if column == 2 and item.status == RenameStatus.OK:
                return QBrush(QColor("#7ee787"))
        if role == Qt.ItemDataRole.BackgroundRole and column == 5:
            if item.status == RenameStatus.INVALID:
                return QBrush(QColor("#49282b"))
            if item.status == RenameStatus.COLLISION:
                return QBrush(QColor("#493b22"))
        if (
            role == Qt.ItemDataRole.FontRole
            and column == 2
            and item.status == RenameStatus.OK
        ):
            font = QFont()
            font.setWeight(QFont.Weight.DemiBold)
            return font
        if role == Qt.ItemDataRole.ToolTipRole and item.message:
            return item.message
        return None

    @staticmethod
    def _status_label(status: RenameStatus) -> str:
        return {
            RenameStatus.OK: "Ready",
            RenameStatus.UNCHANGED: "Unchanged",
            RenameStatus.COLLISION: "Collision",
            RenameStatus.INVALID: "Invalid",
        }[status]

    def flags(self, index: QModelIndex) -> Qt.ItemFlag:
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        result = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        if index.column() == 0:
            result |= Qt.ItemFlag.ItemIsUserCheckable
        return result

    def setData(self, index: QModelIndex, value, role=Qt.ItemDataRole.EditRole) -> bool:
        if (
            not index.isValid()
            or index.column() != 0
            or role != Qt.ItemDataRole.CheckStateRole
        ):
            return False
        item = self._item_for_row(index.row())
        selected = value in (Qt.CheckState.Checked, Qt.CheckState.Checked.value)
        if item.selected == selected:
            return True
        item.selected = selected
        self.dataChanged.emit(index, index, [Qt.ItemDataRole.CheckStateRole])
        self.selection_changed.emit()
        return True

    def set_items(self, items: list[RenameItem]) -> None:
        self.beginResetModel()
        self._items = list(items)
        self._directory_paths = {
            item.source_path for item in self._items if item.source_path.is_dir()
        }
        self._rebuild_visible_rows()
        self.endResetModel()

    def replace_items(self, items: list[RenameItem]) -> None:
        self.set_items(items)

    def set_filter(self, value: str) -> None:
        if value not in self.FILTERS or self._filter == value:
            return
        self.beginResetModel()
        self._filter = value
        self._rebuild_visible_rows()
        self.endResetModel()

    def _rebuild_visible_rows(self) -> None:
        self._visible_rows = []
        for index, item in enumerate(self._items):
            if self._filter == "Changed Only" and item.status != RenameStatus.OK:
                continue
            if self._filter == "Errors/Collisions" and item.status not in {
                RenameStatus.COLLISION,
                RenameStatus.INVALID,
            }:
                continue
            self._visible_rows.append(index)

    def selected_items(self) -> list[RenameItem]:
        return [item for item in self._items if item.selected]