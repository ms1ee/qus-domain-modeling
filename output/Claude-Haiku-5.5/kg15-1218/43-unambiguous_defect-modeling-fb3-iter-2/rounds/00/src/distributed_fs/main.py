"""Entry point: python src/distributed_fs/main.py

Commands are read line by line from stdin until `exit` or end of input.
"""
import os
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.cli import run  # noqa: E402


def main():
    return run()


if __name__ == "__main__":
    sys.exit(main())
