# NR-RenameForge-bulk-rename-utility

RenameForge is an offline bulk-renaming utility. The current implementation
provides a serializable core rule pipeline, portable pre-flight validation,
two-phase filesystem renames, and a SQLite undo journal. The desktop and CLI
modules are importable placeholders; their user interfaces are not implemented
in this milestone.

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

Token metadata is read locally through Pillow and Mutagen when available; absent
or unreadable metadata falls back to empty token values. No runtime network
access is used.

## Tests

Install the declared dependencies in an environment where packages are
available, then run `pytest` from the repository root.
