"""Entry point. Run as: python src/distributed_fs/main.py"""
import os
import sys

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_THIS_DIR)

# When executed as a script, sys.path[0] is this package directory. Remove it so
# that generic module names inside the package cannot shadow standard library
# modules, and put src/ on the path so "distributed_fs" can be imported.
if sys.path and os.path.abspath(sys.path[0]) == _THIS_DIR:
    sys.path.pop(0)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.shell import run_shell  # noqa: E402


def main():
    return run_shell(sys.stdin)


if __name__ == "__main__":
    sys.exit(main())
