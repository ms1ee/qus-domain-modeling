"""Allow running the package with: python -m lottery_system"""

from lottery_system.cli import LotteryCLI


def main() -> None:
    LotteryCLI().run()


if __name__ == "__main__":
    main()
