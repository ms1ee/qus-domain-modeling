"""Entry point: python src/distributed_fs/main.py"""
import os
import sys

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_THIS_DIR)

# When run as a script, sys.path[0] is this package directory. Remove it so that
# module names inside the package cannot shadow other modules, and make src/ importable.
sys.path[:] = [p for p in sys.path if os.path.abspath(p or os.curdir) != _THIS_DIR]
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.cli import main  # noqa: E402

if __name__ == "__main__":
    main()
