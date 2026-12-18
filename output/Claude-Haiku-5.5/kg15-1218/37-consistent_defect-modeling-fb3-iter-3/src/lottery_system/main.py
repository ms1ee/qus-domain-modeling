from lottery_system.cli import LotteryCLI


def main() -> int:
    """Program entry point."""
    try:
        LotteryCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nProgram interrupted. Exiting.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
