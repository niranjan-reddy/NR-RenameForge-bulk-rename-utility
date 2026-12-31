"""Headless batch execution using saved offline rule presets."""

import argparse
import hashlib
import sys
from collections.abc import Sequence
from pathlib import Path

from renameforge.config import accept_eula, has_accepted_eula, read_eula
from renameforge.core.executor import RenameExecutionError, RenameExecutor
from renameforge.core.ingest import collect_directories, collect_files
from renameforge.core.journal import UndoJournal
from renameforge.core.models import RenameItem, RenameStatus
from renameforge.core.rules import (
    Rule,
    apply_rules_to_paths,
    deserialize_rule,
)
from renameforge.core.validator import validate_batch


def _load_rules(journal: UndoJournal, preset_name: str) -> list[Rule]:
    data = journal.load_preset(preset_name)
    if data is None:
        raise ValueError(f"Preset not found: {preset_name}")
    rules: list[Rule] = []
    for entry in data:
        if entry.get("enabled", True) is False:
            continue
        rule_data = entry.get("rule", entry)
        if not isinstance(rule_data, dict):
            raise ValueError(f"Preset {preset_name!r} contains an invalid rule")
        rules.append(deserialize_rule(rule_data))
    return rules


def _format_preview(items: list[RenameItem]) -> str:
    rows = [
        (item.source_path.name, item.target_path.name, item.status.value)
        for item in items
    ]
    widths = [
        max(len(header), *(len(row[index]) for row in rows))
        for index, header in enumerate(("Original Name", "New Name", "Status"))
    ]
    lines = [
        f"{'Original Name':<{widths[0]}}  {'New Name':<{widths[1]}}  Status",
        f"{'-' * widths[0]}  {'-' * widths[1]}  {'-' * widths[2]}",
    ]
    lines.extend(
        f"{old:<{widths[0]}}  {new:<{widths[1]}}  {status}"
        for old, new, status in rows
    )
    return "\n".join(lines)


def main(
    argv: Sequence[str] | None = None,
    *,
    journal: UndoJournal | None = None,
    config_path: str | Path | None = None,
    eula_path: str | Path | None = None,
) -> int:
    """Run CLI preview, apply, or undo; preview is the safe default."""
    parser = argparse.ArgumentParser(
        prog="renameforge",
        description="Rename files or directories using a saved preset.",
    )
    parser.add_argument("--cli", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--version", action="version", version="RenameForge 0.1.0")
    parser.add_argument("paths", nargs="*", help="Files or folders to process")
    parser.add_argument("--preset", help="Saved preset name")
    parser.add_argument(
        "--accept-eula",
        action="store_true",
        help="Accept the displayed EULA on first use",
    )
    action = parser.add_mutually_exclusive_group()
    action.add_argument(
        "--dry-run", action="store_true", help="Preview without renaming (default)"
    )
    action.add_argument(
        "--apply", action="store_true", help="Apply the validated rename"
    )
    action.add_argument(
        "--undo-last", action="store_true", help="Undo the latest completed batch"
    )
    parser.add_argument(
        "--recursive", action="store_true", help="Include files in subfolders"
    )
    parser.add_argument(
        "--directories",
        action="store_true",
        help="Treat each positional path as a directory name to rename",
    )
    args = parser.parse_args(argv)
    if args.directories and args.recursive:
        parser.error("--directories cannot be combined with --recursive")

    try:
        eula_content = read_eula(eula_path)
        eula_text = eula_content.decode("utf-8")
    except (OSError, UnicodeDecodeError, ValueError) as error:
        print(f"Cannot load the EULA; refusing to continue: {error}", file=sys.stderr)
        return 3

    if not has_accepted_eula(config_path, eula_path=eula_path):
        print(eula_text)
        digest = hashlib.sha256(eula_content).hexdigest()
        if args.accept_eula:
            accepted = True
        elif sys.stdin.isatty():
            try:
                accepted = input(
                    'Type "ACCEPT" to agree to the EULA and continue: '
                ).strip() == "ACCEPT"
            except EOFError:
                accepted = False
        else:
            accepted = False
            print(
                "First use requires acceptance. Review the agreement above and "
                "rerun with --accept-eula.",
                file=sys.stderr,
            )
        if not accepted:
            print("EULA not accepted; no operation was performed.", file=sys.stderr)
            return 3
        try:
            accept_eula(config_path, eula_hash=digest)
        except (OSError, ValueError) as error:
            print(f"Could not save EULA acceptance: {error}", file=sys.stderr)
            return 3
        if not has_accepted_eula(config_path, eula_path=eula_path):
            print(
                "Could not verify EULA acceptance; refusing to continue.",
                file=sys.stderr,
            )
            return 3

    store = journal or UndoJournal()

    if args.undo_last:
        if args.paths or args.preset or args.recursive or args.directories:
            parser.error(
                "--undo-last cannot be combined with paths, --preset, "
                "--recursive, or --directories"
            )
        batch = store.get_last_batch()
        if batch is None:
            print("There is no completed batch to undo", file=sys.stderr)
            return 1
        try:
            RenameExecutor(store).undo_last_batch()
        except RenameExecutionError as error:
            print(f"Undo failed: {error}", file=sys.stderr)
            return 1
        print(f"Undid batch {batch.batch_id} ({len(batch.paths)} items)")
        return 0

    if not args.paths:
        parser.error("provide paths to process, or use --undo-last")
    if not args.preset:
        parser.error("--preset is required for preview and apply")
    try:
        rules = _load_rules(store, args.preset)
    except Exception as error:
        print(f"Could not load preset: {error}", file=sys.stderr)
        return 2

    try:
        sources = (
            collect_directories(args.paths)
            if args.directories
            else collect_files(args.paths, recursive=args.recursive)
        )
    except (OSError, ValueError) as error:
        print(f"Could not read the supplied paths: {error}", file=sys.stderr)
        return 2
    if not sources:
        kind = "directories" if args.directories else "files"
        print(f"No {kind} matched the supplied paths", file=sys.stderr)
        return 2
    try:
        targets = apply_rules_to_paths(sources, rules)
    except Exception as error:
        print(f"Could not build preview: {error}", file=sys.stderr)
        return 2
    preview = validate_batch(
        [
            RenameItem(source_path=source, target_path=target)
            for source, target in zip(sources, targets)
        ]
    )
    print(_format_preview(preview))
    blocked = [
        item
        for item in preview
        if item.status in {RenameStatus.COLLISION, RenameStatus.INVALID}
    ]
    if blocked:
        for item in blocked:
            print(f"{item.source_path.name}: {item.message}", file=sys.stderr)
        return 2
    if not args.apply:
        changed_count = sum(
            item.status == RenameStatus.OK for item in preview
        )
        kind = "directory" if args.directories else "file"
        print(f"Dry run: {changed_count} {kind}(s) would be renamed")
        return 0
    try:
        batch_id = RenameExecutor(store).execute_batch(
            preview,
            preset_name=args.preset,
        )
    except RenameExecutionError as error:
        print(f"Rename failed: {error}", file=sys.stderr)
        return 1
    print(f"Applied batch {batch_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())