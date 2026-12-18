"""Entry point: ``python src/main.py [options]``."""

import os
import sys

# Make the modules under src/ importable regardless of the working directory.
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)


def run():
    """Run the CLI and return its exit status."""
    from cli import main as cli_main
    return cli_main()


if __name__ == "__main__":
    sys.exit(run())
