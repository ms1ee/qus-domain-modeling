"""Entry point of the command-line data preprocessing and analysis tool."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from menu import App  # noqa: E402


def main():
    App().run()


if __name__ == "__main__":
    main()
