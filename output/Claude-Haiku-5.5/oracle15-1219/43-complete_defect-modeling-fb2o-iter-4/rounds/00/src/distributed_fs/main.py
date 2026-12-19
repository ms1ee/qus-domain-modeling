"""Entry point. Run from the task root with: python src/distributed_fs/main.py"""
import os
import sys

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_THIS_DIR)

# When run as a script, sys.path[0] is this package directory; replace it with
# src/ so that "distributed_fs" is importable as a package.
if sys.path and os.path.abspath(sys.path[0]) == _THIS_DIR:
    sys.path.pop(0)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
