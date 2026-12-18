"""Entry point. Run as: python src/distributed_fs/main.py"""

import os
import sys

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_PACKAGE_DIR)

# When run as a script, the package directory is sys.path[0]; remove it so that
# modules inside the package cannot shadow standard library modules, and make
# the src/ directory importable so that "distributed_fs" can be imported.
sys.path[:] = [p for p in sys.path if os.path.abspath(p or ".") != _PACKAGE_DIR]
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
