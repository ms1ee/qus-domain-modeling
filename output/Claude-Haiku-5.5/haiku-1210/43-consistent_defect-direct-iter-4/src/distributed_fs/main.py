"""Script entry point: python src/distributed_fs/main.py"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_HERE)

# Remove the package directory from sys.path (added implicitly when running a script)
# so that its module names cannot shadow other modules, then put src/ on sys.path so
# that "distributed_fs.<module>" imports resolve.
sys.path = [p for p in sys.path if os.path.abspath(p or ".") != _HERE]
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
