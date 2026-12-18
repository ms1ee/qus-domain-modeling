"""Entry point: run as `python src/distributed_fs/main.py` from the task root."""

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.dirname(_HERE)

# When run as a script, the package directory itself is sys.path[0]. Remove it
# so its modules cannot shadow standard library modules, and make src/ importable.
sys.path = [p for p in sys.path if os.path.abspath(p or ".") != _HERE]
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from distributed_fs.cli import main  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(main())
