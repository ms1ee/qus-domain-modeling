"""Script entry point.

Run as: python src/distributed_fs/main.py
Makes the package importable as ``distributed_fs`` even when this file is run as a script.
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.dirname(_HERE)

# When executed as a script, sys.path[0] is the package directory itself.
# Remove it so package-internal file names cannot shadow standard library modules,
# and put the src/ directory on the path so "import distributed_fs.<module>" works.
if sys.path and os.path.abspath(sys.path[0] or ".") == _HERE:
    sys.path.pop(0)
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from distributed_fs.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
