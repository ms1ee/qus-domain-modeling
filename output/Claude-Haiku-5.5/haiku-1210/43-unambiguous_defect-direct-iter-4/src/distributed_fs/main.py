"""Entry point. Run as: python src/distributed_fs/main.py"""

import os
import sys

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_PACKAGE_DIR)

# When run as a script, sys.path[0] is the package directory. Remove it so that
# no module in the package can shadow a standard library module, then make the
# src/ directory importable so "distributed_fs" can be imported as a package.
if sys.path and os.path.abspath(sys.path[0]) == _PACKAGE_DIR:
    sys.path.pop(0)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.cli import main  # noqa: E402


if __name__ == "__main__":
    sys.exit(main())
