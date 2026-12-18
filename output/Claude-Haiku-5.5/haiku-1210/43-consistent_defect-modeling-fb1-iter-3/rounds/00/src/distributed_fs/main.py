"""Entry point: python src/distributed_fs/main.py"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.dirname(_HERE)

# When run as a script, sys.path[0] is the package directory itself. Remove it so
# that package modules are not shadowed, and put src/ first so that the
# "distributed_fs" package can be imported with absolute imports.
if sys.path and os.path.abspath(sys.path[0] or os.getcwd()) == _HERE:
    sys.path.pop(0)
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from distributed_fs.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
