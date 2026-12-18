"""Entry point: ``python src/distributed_fs/main.py``.

Works both when executed as a script and when imported as
``distributed_fs.main`` with ``src/`` on ``sys.path``.
"""

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.dirname(_HERE)

# When run as a script, the package directory itself is sys.path[0]; remove it
# so that modules inside the package cannot shadow other imports.
sys.path[:] = [p for p in sys.path if os.path.abspath(p or os.curdir) != _HERE]
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from distributed_fs.cli import main  # noqa: E402


if __name__ == "__main__":
    sys.exit(main())
