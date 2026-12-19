"""Entry point of the command-line data preprocessing and analysis tool.

Run with:  python src/main.py
"""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)


def main():
    from cli import ConsoleApp
    ConsoleApp().run()


if __name__ == "__main__":
    main()
