"""Entry point of the Command Line Board Game Battle and Data Statistics System."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from ui.menu import BattleApp  # noqa: E402


def main():
    app = BattleApp()
    app.run()


if __name__ == "__main__":
    main()
