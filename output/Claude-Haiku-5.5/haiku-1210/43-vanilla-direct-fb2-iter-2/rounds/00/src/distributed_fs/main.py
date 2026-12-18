"""Entry point.

Run from the task root with:  python src/distributed_fs/main.py
"""
import os
import sys

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_PACKAGE_DIR)

# When run as a script, sys.path[0] is the package directory. Remove it so that
# module names such as "client" or "proxy" cannot shadow anything, and make
# sure the parent directory (src/) is importable so "distributed_fs" resolves.
sys.path[:] = [p for p in sys.path if os.path.abspath(p or os.curdir) != _PACKAGE_DIR]
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.cli import Shell  # noqa: E402


def main():
    """Run the interactive command loop and return the exit code."""
    return Shell().run()


if __name__ == "__main__":
    sys.exit(main())
