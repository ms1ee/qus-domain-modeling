"""Application entry point."""

from lottery_system.cli import LotteryCLI


def main() -> int:
    """Start the command-line lottery application and return an exit code."""
    cli = LotteryCLI()
    return cli.run()


if __name__ == "__main__":
    raise SystemExit(main())
