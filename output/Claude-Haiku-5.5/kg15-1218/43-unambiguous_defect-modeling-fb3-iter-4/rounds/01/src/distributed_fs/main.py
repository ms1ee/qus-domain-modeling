"""Entry point. Run as: python src/distributed_fs/main.py"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.dirname(_HERE)

# When run as a script, the package directory is sys.path[0]; remove it so that
# its modules cannot shadow standard library modules, and put src/ on the path so
# that "distributed_fs.<module>" imports resolve.
sys.path[:] = [p for p in sys.path if os.path.abspath(p or os.curdir) != _HERE]
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from distributed_fs.shell import run  # noqa: E402


if __name__ == "__main__":
    sys.exit(run())
