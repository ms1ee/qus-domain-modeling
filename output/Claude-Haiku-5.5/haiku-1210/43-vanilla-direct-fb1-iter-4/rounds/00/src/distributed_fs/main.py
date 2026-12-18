"""Entry point: python src/distributed_fs/main.py"""
import os
import sys

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_THIS_DIR)

# Make "distributed_fs" importable when running as a script, and avoid the
# package directory shadowing any top-level module names.
if _THIS_DIR in sys.path:
    sys.path.remove(_THIS_DIR)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.cli import run  # noqa: E402


if __name__ == "__main__":
    run()
