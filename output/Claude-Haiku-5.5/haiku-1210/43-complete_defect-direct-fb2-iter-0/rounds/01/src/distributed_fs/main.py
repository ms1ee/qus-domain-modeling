"""Entry point: run as `python src/distributed_fs/main.py`."""
import os
import sys

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_PACKAGE_DIR)


def _prepare_sys_path():
    # Remove the package directory itself so its modules cannot shadow
    # standard library modules, then make `src/` importable.
    sys.path[:] = [
        p for p in sys.path
        if os.path.abspath(p or os.curdir) != _PACKAGE_DIR
    ]
    if _SRC_DIR not in sys.path:
        sys.path.insert(0, _SRC_DIR)


_prepare_sys_path()

from distributed_fs.shell import run  # noqa: E402


if __name__ == "__main__":
    sys.exit(run())
