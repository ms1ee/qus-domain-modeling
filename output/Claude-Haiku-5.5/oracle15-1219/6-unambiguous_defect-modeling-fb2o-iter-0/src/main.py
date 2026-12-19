"""Program entry point."""

from src.cli import CLI


def main() -> None:
    """Start the interactive command-line application."""
    CLI().run()


if __name__ == "__main__":
    main()
