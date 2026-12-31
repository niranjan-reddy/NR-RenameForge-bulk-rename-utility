# NR-RenameForge-bulk-rename-utility

RenameForge is an offline bulk-renaming utility for Windows and Linux. It
provides a serializable rule pipeline, portable pre-flight validation,
two-phase filesystem renames, a SQLite undo journal and presets, a PySide6
desktop interface, and a headless CLI. File contents are processed locally.

## Features and architecture

- Compose find/replace (plain text or regex), extension, affix, trim, case,
  sequence, and metadata-token template rules in an ordered pipeline.
- Preview proposed names and validate the selected batch before touching disk;
  duplicate destinations, outside collisions, and invalid names are blocked.
- Run locally on Windows or Linux, with offline EXIF/audio metadata readers when
  their optional file metadata is available.
- Save presets and batch history in a per-user SQLite database using WAL mode.

```text
 Files / folders
       |
       v
 +-------------+       ordered rules       +------------------+
 | Desktop GUI | ------------------------> | Rule + token core |
 | or CLI      | <------------------------ | Preview targets   |
 +-------------+                           +--------+---------+
                                                    |
                                           pre-flight validation
                                                    |
                                                    v
                                  UUID staging -> final destinations
                                                    |
                                                    v
                                     SQLite WAL undo journal
                                                    |
                                          undo last batch
```

### Rule pipeline example

Rules run in order, and each rule receives the previous rule's output. For
example, `FindReplaceRule(find="IMG_", replace="vacation_")`, then a
`SequenceRule(position="prefix", padding=3)`, then an extension rule replacing
`.jpeg` with `.jpg` turns `IMG_beach.jpeg` into `001vacation_beach.jpg` (assuming
the first counter is `1`). A token template can instead build names from local
values such as `{date_mod:%Y-%m-%d}_{parent}_{num:03d}_{name}.{ext}`.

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

## Network shares and directory names

RenameForge can rename files and directories on network locations that the
operating system exposes as accessible filesystem paths. On Windows, use a
mapped drive or UNC path such as `\\server\share\photos`; on Linux, use the
mounted share path such as `/mnt/team/photos`. The app uses ordinary filesystem
APIs against those paths: it does not implement SMB, NFS, FTP, or credential
handling, and it makes no network connections of its own.

The existing **Add Folder** action (and a folder passed without
`--directories`) continues to add files contained in that folder. To rename a
directory itself, choose **Add Folder Names** in the desktop app, or pass exact
directory paths with `--directories` in the CLI:

```shell
PYTHONPATH=src python -m renameforge.main --cli --directories \
  "/mnt/team/old-project" --preset "Directory Cleanup" --dry-run
PYTHONPATH=src python -m renameforge.main --cli --directories \
  "/mnt/team/old-project" --preset "Directory Cleanup" --apply
```

The selected directory is renamed as a single filesystem entry, and its
contents move with it unchanged. Rename descendants in a separate batch: a
changing directory and any selected descendant cannot be renamed together
because moving the parent would invalidate the descendant's source path. Ensure
the share is mounted/reachable and that your account has the required
permissions before previewing and applying.
Directory rules operate on the full directory name; extension-only rules have
no effect on directories.

Network operations remain subject to server and mount behavior. Two-phase
staging and rollback are best-effort if a connection drops, another client
changes the same names, or the server rejects an operation; temporary
`.rf_tmp_<uuid>` entries may need manual recovery after a severe disconnect.
The undo journal is stored locally, so undo also requires the same journal and
the network paths to be available. Keep an independent backup before applying
changes to a share.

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
Use `--directories` to treat each positional path as an exact directory name
to rename; this mode cannot be combined with `--recursive`.

For a first non-interactive run, explicitly acknowledge the displayed EULA:

```shell
PYTHONPATH=src python -m renameforge.main --cli /path/to/photos --preset "Photo Cleanup" --dry-run --accept-eula
```

## Safety and undo

RenameForge validates the complete selected preview before filesystem writes.
It checks portable filename restrictions, reserved Windows device names, path
length, duplicate targets, and existing targets outside the batch. A rename
batch first moves every source to a unique `.rf_tmp_<uuid>` sibling and only
then moves staged files to their destinations, so cycles and swaps do not
overwrite one another. If an operation fails, the executor attempts to restore
the original paths. Successful batches are recorded in the local SQLite WAL
journal; **Undo Last Batch** validates current paths and performs a similarly
staged reverse rename. On network shares, server or connection failures can
prevent rollback, so keep a separate backup and verify that the share is
reachable before applying bulk operations.

## Personal and non-profit license

RenameForge is licensed only for private personal, non-commercial use and
internal non-commercial use by qualifying non-profit or public educational
organizations. Commercial/business/government use and redistribution are not
permitted without separate written permission. The software is supplied free
of charge and as-is, subject to mandatory statutory exceptions. Read the full
terms in `LICENSE` and `EULA.md`; legal enforceability should be reviewed by
qualified counsel. The installer and first application launch both require
explicit EULA acceptance.

## Packaging

Packaging is offline and does not download tools or dependencies. Install
Python 3.12+ and all entries in `requirements.txt` from an available local
source before building. The scripts run tests first where specified and then
generate the 256x256 platform icons with Pillow.

### Windows

On Windows, install Inno Setup 6 and make `ISCC.exe` available on `PATH` (or in
its standard `Program Files (x86)` directory). From PowerShell at the repo root:

```powershell
.\build\windows\build_windows.ps1
```

This runs `pytest`, creates `build/windows/renameforge.ico`, builds the
PyInstaller onedir app using `build/windows/RenameForge.spec`, and compiles
`build/windows/installer.iss`. The resulting installer is
`dist/installer/RenameForge-Setup-v1.0.0.exe`. Its EULA page requires explicit
acceptance; silent setup also requires `/ACCEPTEULA=yes`. The Explorer context
menu integration for directories and directory backgrounds is an unchecked,
optional installer task.

### Linux

On a Linux host with local PyInstaller/Pillow/pytest dependencies and
`dpkg-deb`, run:

```sh
./build/linux/build_linux.sh
```

The script creates `build/linux/renameforge.png`, builds the onedir app with
`build/linux/RenameForge-linux.spec`, then writes an architecture-specific
`.deb` and portable `.tar.gz` under `dist/`. The Debian package installs the
launcher and icon, plus `EULA.md` and `LICENSE` under
`/usr/share/doc/renameforge/`. From the portable archive, launch
`./RenameForge/RenameForge` after extraction. Build each platform on its target
OS; PyInstaller bundles are not cross-platform.

Both packaged platforms retain per-user first-run EULA acceptance. Generated
icons and packaging sources are checked in; build outputs under `dist/` are not.

The supplied legal documents are project terms, not a legal opinion; obtain
qualified German legal review before distribution.

Token metadata is read locally through Pillow and Mutagen when available; absent
or unreadable metadata falls back to empty token values. No runtime network
access is used.

## Tests

Install the declared dependencies in an environment where packages are
available, then run `pytest` from the repository root.
