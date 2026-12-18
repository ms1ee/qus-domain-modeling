"""Entry point of the command line board game battle and data statistics system."""
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from ui.console import ConsoleApp  # noqa: E402


def main():
    app = ConsoleApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
