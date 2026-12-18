"""Entry point: python src/distributed_fs/main.py

Works when run as a script: the src/ directory is put on sys.path so that the
package ``distributed_fs`` can be imported, and the script's own directory is
removed from sys.path to avoid module name shadowing.
"""
import os
import sys


def _bootstrap():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    src_dir = os.path.dirname(script_dir)
    sys.path[:] = [
        entry for entry in sys.path
        if os.path.abspath(entry or os.curdir) != script_dir
    ]
    if src_dir not in sys.path:
        sys.path.insert(0, src_dir)


def run():
    _bootstrap()
    from distributed_fs.cli import main as cli_main
    return cli_main()


if __name__ == "__main__":
    raise SystemExit(run())
