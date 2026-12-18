"""Entry point of the simplified distributed file system.

Run from the task root with:  python src/distributed_fs/main.py
"""
import os
import sys

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_PACKAGE_DIR)

# When executed as a script, sys.path[0] is the package directory itself.
# Remove it so that its modules cannot shadow standard library names, and make
# the parent "src" directory importable so that "distributed_fs" resolves.
if sys.path and os.path.abspath(sys.path[0]) == _PACKAGE_DIR:
    sys.path.pop(0)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.cli import main  # noqa: E402


if __name__ == "__main__":
    sys.exit(main())
