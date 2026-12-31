"""Desktop application entry point."""


def main() -> int:
    """Launch the desktop shell when the GUI is implemented."""
    from renameforge.desktop.main_window import run

    return run()


if __name__ == "__main__":
    raise SystemExit(main())