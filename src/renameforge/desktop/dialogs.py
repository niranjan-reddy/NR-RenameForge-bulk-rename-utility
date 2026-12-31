"""Preset and license dialogs for the RenameForge desktop application."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QMessageBox,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from renameforge.config import get_eula_path, read_eula


def eula_path() -> Path:
    """Return the bundled Markdown EULA location."""
    return get_eula_path()


class EulaDialog(QDialog):
    """Present the license and require an explicit first-run acceptance."""

    def __init__(
        self,
        markdown: str,
        *,
        acceptance_required: bool,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.acceptance_required = acceptance_required
        self.setWindowTitle("RenameForge — Legal / EULA")
        self.setMinimumSize(620, 480)
        layout = QVBoxLayout(self)
        heading = QLabel("RenameForge End-User License Agreement")
        heading.setObjectName("dialogHeading")
        layout.addWidget(heading)
        content = QTextBrowser()
        content.setOpenExternalLinks(False)
        content.setMarkdown(markdown)
        layout.addWidget(content, 1)

        buttons = QDialogButtonBox()
        if acceptance_required:
            self.accept_button = QPushButton(
                "I Accept (Personal & Non-Profit Use Only)"
            )
            self.accept_button.setObjectName("primaryButton")
            self.accept_button.clicked.connect(self.accept)
            buttons.addButton(
                self.accept_button, QDialogButtonBox.ButtonRole.AcceptRole
            )
            decline = buttons.addButton(
                "Decline and Exit", QDialogButtonBox.ButtonRole.RejectRole
            )
            decline.clicked.connect(self.reject)
        else:
            close = buttons.addButton(QDialogButtonBox.StandardButton.Close)
            close.clicked.connect(self.accept)
        layout.addWidget(buttons)

    def reject(self) -> None:
        super().reject()


def show_eula(
    parent: QWidget | None = None,
    *,
    acceptance_required: bool = False,
    path: str | Path | None = None,
    on_accept: Callable[[str], None] | None = None,
) -> bool:
    """Show the bundled EULA; fail closed if the license cannot be read."""
    try:
        content = read_eula(path)
        markdown = content.decode("utf-8")
    except (OSError, UnicodeDecodeError, ValueError) as error:
        QMessageBox.critical(
            parent,
            "License unavailable",
            f"RenameForge cannot display its license and will not continue.\n\n{error}",
        )
        return False
    if not markdown.strip():
        QMessageBox.critical(
            parent,
            "License unavailable",
            "RenameForge cannot display its license and will not continue.",
        )
        return False
    dialog = EulaDialog(
        markdown, acceptance_required=acceptance_required, parent=parent
    )
    accepted = dialog.exec() == QDialog.DialogCode.Accepted
    if accepted and on_accept is not None:
        try:
            on_accept(hashlib.sha256(content).hexdigest())
        except (OSError, ValueError) as error:
            QMessageBox.critical(
                parent,
                "Could not save acceptance",
                f"RenameForge cannot record your acceptance and will exit.\n\n{error}",
            )
            return False
    return accepted


class AboutDialog(QDialog):
    """Small about view, with access to the full legal text via the toolbar."""

    def __init__(self, parent: QWidget | None = None) -> None:
        from renameforge import __version__

        super().__init__(parent)
        self.setWindowTitle("About RenameForge")
        layout = QVBoxLayout(self)
        label = QLabel(
            "<b>RenameForge</b><br>Offline bulk renaming utility<br>"
            f"Version {__version__}"
        )
        label.setTextFormat(Qt.TextFormat.RichText)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(label)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        layout.addWidget(close)