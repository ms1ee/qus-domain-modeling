"""Entry point. Run as: python src/distributed_fs/main.py"""
import os
import sys


def _bootstrap():
    """Make the package importable as 'distributed_fs' when run as a script."""
    script_dir = os.path.dirname(os.path.abspath(__file__))
    src_dir = os.path.dirname(script_dir)
    # Remove the script directory so its modules cannot shadow stdlib modules.
    sys.path[:] = [p for p in sys.path
                   if os.path.abspath(p or os.curdir) != script_dir]
    if src_dir not in sys.path:
        sys.path.insert(0, src_dir)


def run():
    _bootstrap()
    from distributed_fs.cli import main
    main()


if __name__ == "__main__":
    run()
