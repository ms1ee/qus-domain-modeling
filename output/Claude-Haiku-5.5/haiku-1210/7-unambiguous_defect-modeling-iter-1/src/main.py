"""Entry point for the command-line board game battle and statistics system."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cli.app import App  # noqa: E402


def main():
    app = App()
    app.run()


if __name__ == "__main__":
    main()
