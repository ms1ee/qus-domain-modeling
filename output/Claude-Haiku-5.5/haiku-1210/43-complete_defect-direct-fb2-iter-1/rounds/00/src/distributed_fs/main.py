"""Entry point: run as `python src/distributed_fs/main.py`."""
import os
import sys

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_PACKAGE_DIR)

# Running as a script puts the package directory at sys.path[0]; remove it so
# that module names inside the package cannot shadow other modules, then make
# the src/ directory importable so that `distributed_fs` can be imported.
if sys.path and os.path.abspath(sys.path[0]) == _PACKAGE_DIR:
    sys.path.pop(0)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
