"""Entry point: run as ``python src/distributed_fs/main.py`` from the task root."""
import os
import sys

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_PACKAGE_DIR)


def _prepare_sys_path():
    # Remove the package directory from sys.path so that its module names
    # cannot shadow standard library modules, then make "src/" importable.
    sys.path[:] = [
        entry for entry in sys.path
        if os.path.abspath(entry or ".") != _PACKAGE_DIR
    ]
    if _SRC_DIR not in sys.path:
        sys.path.insert(0, _SRC_DIR)


_prepare_sys_path()

from distributed_fs.shell import main  # noqa: E402


if __name__ == "__main__":
    sys.exit(main())
