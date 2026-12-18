"""Entry point. Run as: python src/distributed_fs/main.py"""
import os
import sys

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_PACKAGE_DIR)

# Make "distributed_fs" importable and avoid the package directory shadowing
# top-level module names when this file is executed as a script.
sys.path[:] = [p for p in sys.path if os.path.abspath(p or os.curdir) != _PACKAGE_DIR]
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.shell import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
