"""Entry point for the team building smart lottery system."""

from lottery_system.cli import LotteryCLI


def main() -> None:
    LotteryCLI().run()


if __name__ == "__main__":
    main()
