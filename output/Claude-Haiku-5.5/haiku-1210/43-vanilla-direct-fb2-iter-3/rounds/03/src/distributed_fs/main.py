"""Entry point: python src/distributed_fs/main.py

Works when run as a script (no -m). Ensures that src/ is the import root so
that the package modules can import each other as ``distributed_fs.<module>``.
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.dirname(_HERE)

# When run as a script, sys.path[0] is the package directory itself. Replace it
# with src/ so that package names resolve correctly and the package directory
# does not shadow standard library modules.
if sys.path and os.path.abspath(sys.path[0]) == _HERE:
    sys.path[0] = _SRC
elif _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from distributed_fs.cli import main  # noqa: E402


if __name__ == "__main__":
    sys.exit(main())
