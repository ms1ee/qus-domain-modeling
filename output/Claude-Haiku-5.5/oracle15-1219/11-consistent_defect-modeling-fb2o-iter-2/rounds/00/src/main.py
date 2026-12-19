"""Entry point of the platform command-line interface."""

import sys
from typing import Optional, Sequence

from src.cli import main as cli_main


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run the command-line interface and return a process exit code."""
    return cli_main(argv)


if __name__ == "__main__":
    sys.exit(main())
