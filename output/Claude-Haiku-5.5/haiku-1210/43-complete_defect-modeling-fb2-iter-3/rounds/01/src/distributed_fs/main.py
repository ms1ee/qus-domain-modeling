"""Entry point: run with `python src/distributed_fs/main.py` from any working directory."""
import os
import sys

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_PACKAGE_DIR)


def _prepare_sys_path():
    # Remove the package directory from sys.path so its modules cannot shadow
    # standard library modules, then make src/ importable as the parent package root.
    while _PACKAGE_DIR in sys.path:
        sys.path.remove(_PACKAGE_DIR)
    if _SRC_DIR not in sys.path:
        sys.path.insert(0, _SRC_DIR)


def _run():
    _prepare_sys_path()
    from distributed_fs.cli import main as cli_main
    return cli_main()


if __name__ == "__main__":
    sys.exit(_run())
