"""Entry point: run ``python src/distributed_fs/main.py`` from any working directory."""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.dirname(_HERE)


def _prepare_sys_path():
    # Remove the package directory from sys.path so its modules cannot shadow
    # standard library modules, then make ``src/`` importable.
    sys.path = [p for p in sys.path if os.path.abspath(p or os.curdir) != _HERE]
    if _SRC not in sys.path:
        sys.path.insert(0, _SRC)


_prepare_sys_path()

from distributed_fs.cli import run  # noqa: E402

if __name__ == "__main__":
    run()
