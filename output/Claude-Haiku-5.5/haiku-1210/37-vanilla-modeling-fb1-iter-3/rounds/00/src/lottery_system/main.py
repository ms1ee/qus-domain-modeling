"""Program entry point."""

from lottery_system.cli import LotteryApp


def main() -> None:
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nLottery system closed.")


if __name__ == "__main__":
    main()
