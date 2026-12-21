import sys


def main() -> int:
    # `python -m goveehome` opens the GUI, `python -m goveehome <command>`
    # behaves like goveehome-cli.
    # --background (start with the computer) belongs to the GUI
    if [a for a in sys.argv[1:] if a != "--background"]:
        from goveehome.cli import main as cli_main
        return cli_main()
    from goveehome.ui.app import main as gui_main
    return gui_main()


if __name__ == "__main__":
    sys.exit(main())
