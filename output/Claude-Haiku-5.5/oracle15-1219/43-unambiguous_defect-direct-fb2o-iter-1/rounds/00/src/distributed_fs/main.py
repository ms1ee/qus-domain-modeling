"""Entry point of the distributed file system.

Run from the task root with:  python src/distributed_fs/main.py
"""
import os
import sys

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_PACKAGE_DIR)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.cli import run  # noqa: E402


if __name__ == "__main__":
    sys.exit(run())
