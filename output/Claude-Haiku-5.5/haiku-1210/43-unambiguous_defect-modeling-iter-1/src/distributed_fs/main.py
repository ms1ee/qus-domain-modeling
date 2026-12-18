"""Entry point: run with `python src/distributed_fs/main.py` from the task root."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.cli import CommandLineInterface  # noqa: E402


def main():
    cli = CommandLineInterface()
    return cli.run()


if __name__ == "__main__":
    sys.exit(main())
