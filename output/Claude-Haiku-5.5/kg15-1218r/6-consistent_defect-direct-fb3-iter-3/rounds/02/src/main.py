"""Entry point: python src/main.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cli import App  # noqa: E402


def main():
    App().run()


if __name__ == "__main__":
    main()
