"""Program entry point."""

from lottery_system.cli import LotteryCLI


def main() -> None:
    """Start the interactive lottery program."""
    LotteryCLI().run()


if __name__ == "__main__":
    main()
