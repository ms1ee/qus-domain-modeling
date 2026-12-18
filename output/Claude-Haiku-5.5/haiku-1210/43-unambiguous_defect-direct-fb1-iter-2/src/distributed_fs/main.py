"""Entry point: python src/distributed_fs/main.py"""
import os
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.shell import Shell  # noqa: E402


def main():
    return Shell().run()


if __name__ == "__main__":
    sys.exit(main())
