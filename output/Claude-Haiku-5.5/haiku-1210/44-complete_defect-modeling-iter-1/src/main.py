"""Entry point of the Beijing Subway fare calculation system."""
from __future__ import annotations

import sys

from cli import SubwayCLI, parse_args, run_data_check
from data_loader import DATA_FILE_PATH, DataLoadError
from data_manager import DataManager


def main(argv: list[str] | None = None) -> int:
    """Run the program and return a process exit code."""
    args = parse_args(argv)
    try:
        data_manager = DataManager(DATA_FILE_PATH)
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_data_check(data_manager, sys.stdout)

    cli = SubwayCLI(data_manager, args)
    cli.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
