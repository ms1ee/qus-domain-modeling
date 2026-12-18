"""Program entry point for the Command Line Board Game Battle and Data Statistics System."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from app import App  # noqa: E402


def main():
    if sys.version_info < (3, 10):
        print("需要 Python 3.10 或更高版本。")
        return
    App().run()


if __name__ == "__main__":
    main()
