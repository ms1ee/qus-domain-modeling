"""Entry point. Run with: python src/distributed_fs/main.py"""

import os
import sys

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_THIS_DIR)


def _prepare_path():
    # Remove the package directory from sys.path (running a script puts it there)
    # so that package modules never shadow standard library modules, and make
    # sure src/ is importable so that "distributed_fs" resolves.
    sys.path[:] = [p for p in sys.path if os.path.abspath(p or os.curdir) != _THIS_DIR]
    if _SRC_DIR not in sys.path:
        sys.path.insert(0, _SRC_DIR)


_prepare_path()

from distributed_fs.shell import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
