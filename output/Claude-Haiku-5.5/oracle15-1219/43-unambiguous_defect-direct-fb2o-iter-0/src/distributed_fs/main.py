"""Entry point: python src/distributed_fs/main.py"""

import os
import sys

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_PACKAGE_DIR)

# When run as a script, sys.path[0] is the package directory; remove it so
# its modules cannot shadow others, and make src/ importable.
if sys.path and os.path.abspath(sys.path[0] or ".") == _PACKAGE_DIR:
    del sys.path[0]
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
