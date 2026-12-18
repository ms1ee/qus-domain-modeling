"""Entry point. Run with: python src/distributed_fs/main.py"""

import os
import sys

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_PACKAGE_DIR)


def _prepare_sys_path():
    """Make the 'distributed_fs' package importable when run as a script.

    The package directory itself is removed from sys.path so that its modules
    cannot shadow standard library modules, and src/ is put in front instead.
    """
    package_norm = os.path.normcase(_PACKAGE_DIR)
    sys.path[:] = [
        p for p in sys.path
        if os.path.normcase(os.path.abspath(p or os.curdir)) != package_norm
    ]
    if _SRC_DIR not in sys.path:
        sys.path.insert(0, _SRC_DIR)


_prepare_sys_path()

from distributed_fs.cli import main  # noqa: E402


if __name__ == "__main__":
    sys.exit(main())
