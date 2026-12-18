"""Entry point: python src/distributed_fs/main.py"""

import os
import sys

_PKG_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_PKG_DIR)

# When run as a script, sys.path[0] is the package directory. Remove it so that
# module names inside it cannot shadow standard library modules, and make src/
# importable so that "distributed_fs" resolves as a package.
sys.path[:] = [p for p in sys.path if os.path.abspath(p or os.curdir) != _PKG_DIR]
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.shell import main  # noqa: E402

if __name__ == "__main__":
    main()
