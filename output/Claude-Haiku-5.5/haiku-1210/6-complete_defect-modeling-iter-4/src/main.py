"""Program entry point. Run from the project root with: python -m src.main"""
from src.cli import CommandLineApp


def main() -> None:
    CommandLineApp().run()


if __name__ == "__main__":
    main()
