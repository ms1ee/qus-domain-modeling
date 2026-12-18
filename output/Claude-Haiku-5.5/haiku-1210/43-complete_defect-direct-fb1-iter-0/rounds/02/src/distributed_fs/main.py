"""Entry point: python src/distributed_fs/main.py

Works both when run as a script and when the package is imported with src/ on sys.path.
"""
import os
import sys


def _bootstrap_path():
    package_dir = os.path.dirname(os.path.abspath(__file__))
    src_dir = os.path.dirname(package_dir)
    # When run as a script, sys.path[0] is the package directory. Remove it so that
    # module names inside the package cannot shadow standard library modules.
    if sys.path and os.path.abspath(sys.path[0]) == package_dir:
        sys.path.pop(0)
    if src_dir not in sys.path:
        sys.path.insert(0, src_dir)


def run():
    _bootstrap_path()
    from distributed_fs.cli import main as cli_main
    return cli_main()


if __name__ == "__main__":
    sys.exit(run())
