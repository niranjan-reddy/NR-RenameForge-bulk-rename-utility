# NR-RenameForge-bulk-rename-utility

RenameForge is an offline bulk-renaming utility for Windows and Linux. It
provides a serializable rule pipeline, portable pre-flight validation,
two-phase filesystem renames, a SQLite undo journal and presets, a PySide6
desktop interface, and a headless CLI. File contents are processed locally.

## Core API

Run from the repository root with `src` on `PYTHONPATH`, or use the included
`pytest.ini` configuration when running tests:

```python
from pathlib import Path

from renameforge.core.executor import RenameExecutor
from renameforge.core.journal import UndoJournal
from renameforge.core.models import RenameItem
from renameforge.core.rules import FindReplaceRule, apply_rules_to_paths
from renameforge.core.validator import validate_batch

sources = [Path("photos/old_name.jpg")]
targets = apply_rules_to_paths(sources, [FindReplaceRule(find="old", replace="new")])
preview = validate_batch(
    [RenameItem(source_path=source, target_path=target)
     for source, target in zip(sources, targets)]
)
executor = RenameExecutor(UndoJournal())
batch_id = executor.execute_batch(preview, preset_name="photo cleanup")
executor.undo_last_batch()
```

## Desktop application

Install `requirements.txt` in a Python 3.12+ environment, then launch with
`PYTHONPATH=src python -m renameforge.main [file-or-folder ...]`. The desktop
window supports drag-and-drop, folder glob filters, recursive ingestion, live
preview, editable rule pipelines, saved presets, batch execution, and undo.
The first launch requires acceptance of the root `EULA.md`; the accepted
document's SHA-256 digest is saved in the platform-specific RenameForge
`config.json`, so changed or missing terms require fresh acceptance. The same
agreement is included in PyInstaller builds alongside `LICENSE`.

## Command-line interface

Saved presets can be previewed safely before applying them:

```shell
PYTHONPATH=src python -m renameforge.main --cli /path/to/photos --preset "Photo Cleanup" --dry-run
PYTHONPATH=src python -m renameforge.main --cli /path/to/photos --preset "Photo Cleanup" --apply
PYTHONPATH=src python -m renameforge.main --cli --undo-last
```

On first use, the CLI displays `EULA.md` and asks you to type `ACCEPT`; in
non-interactive runs, review the displayed terms and repeat the command with
`--accept-eula`. No operation runs if the EULA is missing, invalid, or declined.

The CLI accepts individual files and folders as positional paths; use
`--recursive` to include subfolders. Presets created in the desktop app are
available to the CLI through the same local SQLite database. Dry-run is the
default when neither `--dry-run` nor `--apply` is specified.

## Packaging

Build the PyInstaller onedir bundle from the repository root with
`python -m PyInstaller --noconfirm RenameForge.spec`. On Linux,
`build/linux/build_linux.sh` also creates a `.deb` and `.tar.gz` in `dist/`;
Inno Setup can compile `build/windows/installer.iss` after the PyInstaller
bundle exists. The Windows installer presents `EULA.md`; silent installation
is blocked unless launched with `/ACCEPTEULA=yes`. Both platforms still require
per-user first-run acceptance inside the application.

The supplied legal documents are project terms, not a legal opinion; obtain
qualified German legal review before distribution.

Token metadata is read locally through Pillow and Mutagen when available; absent
or unreadable metadata falls back to empty token values. No runtime network
access is used.

## Tests

Install the declared dependencies in an environment where packages are
available, then run `pytest` from the repository root.
