"""Entry point. Run as: python src/distributed_fs/main.py"""
import os
import sys


def _prepare_sys_path():
    """Make the 'distributed_fs' package importable when run as a script."""
    package_dir = os.path.dirname(os.path.abspath(__file__))
    src_dir = os.path.dirname(package_dir)
    cleaned = []
    for entry in sys.path:
        if os.path.abspath(entry or os.curdir) != package_dir:
            cleaned.append(entry)
    sys.path[:] = cleaned
    if os.path.abspath(src_dir) not in [os.path.abspath(p or os.curdir) for p in sys.path]:
        sys.path.insert(0, src_dir)


if __name__ == "__main__":
    _prepare_sys_path()
    from distributed_fs.cli import run

    sys.exit(run())
