"""Program entry point. Run with: python src/main.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cli import Application  # noqa: E402


def main():
    return Application().run()


if __name__ == "__main__":
    sys.exit(main())
