"""RenameForge application entry point and path-aware desktop dispatch."""

import argparse
import sys
from collections.abc import Sequence

from renameforge import __version__


def main(argv: Sequence[str] | None = None) -> int:
    """Dispatch headless CLI requests or start the GUI with supplied paths."""
    arguments = list(sys.argv[1:] if argv is None else argv)
    if "--cli" in arguments:
        from renameforge.cli import main as cli_main

        arguments.remove("--cli")
        return cli_main(arguments)

    parser = argparse.ArgumentParser(
        prog="renameforge",
        description="Offline bulk file renaming utility.",
    )
    parser.add_argument(
        "--version", action="version", version=f"RenameForge {__version__}"
    )
    parser.add_argument(
        "paths", nargs="*", help="Files or folders to open in RenameForge"
    )
    args = parser.parse_args(arguments)
    from renameforge.desktop.main_window import run

    return run(args.paths)


if __name__ == "__main__":
    raise SystemExit(main())