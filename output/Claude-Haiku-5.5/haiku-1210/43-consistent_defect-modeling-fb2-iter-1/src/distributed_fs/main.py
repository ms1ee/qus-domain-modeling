"""Entry point: python src/distributed_fs/main.py

Commands are read line by line from stdin until 'exit' or end of input.
"""

import os
import sys

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_THIS_DIR)

# When executed as a script, sys.path[0] is this package directory. Remove it so
# that package modules never shadow standard library modules, and make sure the
# src/ directory is importable so that "distributed_fs.<module>" resolves.
sys.path[:] = [p for p in sys.path if os.path.abspath(p or os.curdir) != _THIS_DIR]
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.cli import CommandLineInterface  # noqa: E402


def main():
    # Make output visible immediately, even when stdout is a pipe.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(line_buffering=True)
        except (AttributeError, ValueError):
            pass
    try:
        cli = CommandLineInterface()
        return cli.run(sys.stdin)
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
