"""Program entry point."""

from lottery_system.cli import LotterySystemCLI


def main() -> int:
    """Start the interactive command-line lottery system."""
    LotterySystemCLI().run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
