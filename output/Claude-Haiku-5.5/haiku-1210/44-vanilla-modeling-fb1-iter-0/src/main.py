"""Command-line entry point for the Beijing Subway fare calculation system.

Usage examples:
    python src/main.py
    python -m src.main --mode least_transfer --format json
    python src/main.py --check_data
    python src/main.py --output_file results.txt --max_transfers 2 --line_preference "Line 1"

In interactive mode enter queries as "Starting Station; Ending Station".
Type 'q' (or 'quit' / 'exit') to leave the program.
"""

import argparse
import os
import sys

# Make sibling modules importable both as ``python src/main.py`` and ``python -m src.main``.
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from data_integrity import check_data_integrity, format_integrity_report  # noqa: E402
from data_loader import DataLoadError  # noqa: E402
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES  # noqa: E402
from query_service import QueryError, QueryService  # noqa: E402
from subway_network import SubwayNetwork  # noqa: E402

EXIT_WORDS = ("q", "quit", "exit")
INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class InputFormatError(ValueError):
    """Raised when the interactive input does not follow the 'A; B' format."""


def non_negative_int(text):
    """argparse type: parse a non-negative integer."""
    try:
        value = int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: '{text}'") from exc
    if value < 0:
        raise argparse.ArgumentTypeError("value must be non-negative")
    return value


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI)."
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", dest="output_format", choices=("text", "json"),
                        default="text", help="output format (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=non_negative_int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help='preferred line, e.g. "Line 1"')
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser.parse_args(argv)


def parse_station_pair(text):
    """Split an input of the form 'Starting Station; Ending Station'.

    Raises:
        InputFormatError: If the input does not contain exactly one semicolon
            separating two non-empty station names.
    """
    parts = text.split(";")
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    return parts[0].strip(), parts[1].strip()


def append_to_file(path, content):
    """Append a rendered report to ``path``, separated from earlier results."""
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n\n")


def run_check_data(network) -> int:
    """Run the integrity check, print the result and return an exit code."""
    report = check_data_integrity(network)
    print(format_integrity_report(report))
    return 0 if report.passed else 1


def interactive_loop(service, args) -> int:
    """Run continuous query cycles until the user quits or input ends."""
    print("=" * 60)
    print("Beijing Subway Fare Calculator")
    print(f"Mode: {args.mode} | Format: {args.output_format}")
    print("Enter a query as 'Starting Station; Ending Station' (or 'q' to quit).")
    print("=" * 60)

    while True:
        try:
            line = input("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break

        stripped = line.strip()
        if stripped.lower() in EXIT_WORDS:
            break
        if not stripped:
            continue

        try:
            start, end = parse_station_pair(stripped)
            result = service.run_query(
                start,
                end,
                mode=args.mode,
                max_transfers=args.max_transfers,
                line_preference=args.line_preference,
                output_format=args.output_format,
            )
        except InputFormatError as exc:
            print(f"Error: {exc}")
            continue
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # keep the session alive on unexpected failures
            print(f"Error: unexpected failure while processing query: {exc}")
            continue

        print(result.report.content)

        if args.output_file:
            try:
                append_to_file(args.output_file, result.report.content)
                print(f"Result appended to {args.output_file}")
            except OSError as exc:
                print(f"Error: cannot write output file '{args.output_file}': {exc}")
    print("Goodbye.")
    return 0


def main(argv=None) -> int:
    """Program entry point. Returns the process exit code."""
    args = parse_args(argv)

    try:
        network = SubwayNetwork()
    except DataLoadError as exc:
        print(f"Error: failed to load subway data: {exc}")
        return 1

    if args.check_data:
        return run_check_data(network)

    service = QueryService(network)
    return interactive_loop(service, args)


if __name__ == "__main__":
    sys.exit(main())
