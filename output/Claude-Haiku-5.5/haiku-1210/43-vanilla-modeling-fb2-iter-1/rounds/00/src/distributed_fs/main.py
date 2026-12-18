"""Entry point: run with ``python src/distributed_fs/main.py`` from the task root."""
import os
import sys

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_PACKAGE_DIR)

# When run as a script, sys.path[0] is the package directory. Remove it so that
# module names inside the package cannot shadow standard library modules, and
# put src/ on sys.path so that "distributed_fs" can be imported as a package.
if sys.path and os.path.abspath(sys.path[0]) == _PACKAGE_DIR:
    sys.path.pop(0)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.cli import run  # noqa: E402

if __name__ == "__main__":
    sys.exit(run())
