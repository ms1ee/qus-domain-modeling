"""Program entry point. Run from the project root with: python -m src.main"""

from .app import App


def main() -> None:
    App().run()


if __name__ == "__main__":
    main()
