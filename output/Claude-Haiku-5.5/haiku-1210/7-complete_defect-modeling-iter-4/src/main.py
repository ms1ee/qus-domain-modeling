"""Entry point for the Command Line Board Game Battle and Data Statistics System."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import Application  # noqa: E402


def main():
    Application().run()


if __name__ == "__main__":
    main()
