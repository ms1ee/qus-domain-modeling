"""Program entry point."""

from lottery_system.cli import LotteryCLI


def main() -> None:
    cli = LotteryCLI()
    cli.run()


if __name__ == "__main__":
    main()
