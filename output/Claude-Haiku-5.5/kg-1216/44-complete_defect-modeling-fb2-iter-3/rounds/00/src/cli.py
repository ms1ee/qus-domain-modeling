"""Command-line interface for the Beijing Subway fare calculation system.

Usage examples:
    python src/main.py
    python src/main.py --mode comprehensive --format json
    python src/main.py --mode least_transfer --max_transfers 2 --line_preference "Line 1"
    python src/main.py --output_file results/query.txt
    python src/main.py --check_data
"""

import argparse
import datetime
import sys

from data_loader import DATA_FILE_PATH, DataError
from data_manager import DataManager
from pathfinding import (
    DEFAULT_MODE,
    VALID_MODES,
    NoPathError,
    PathfindingConfig,
)
from path_service import (
    InputFormatError,
    QueryError,
    RouteService,
    SameStationError,
    UnknownStationError,
    parse_query_input,
)
from reporter import FORMAT_JSON, FORMAT_TEXT, Report, format_json, format_text

EXIT_COMMANDS = ("quit", "exit", "q")


def build_parser():
    """Create the argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI)."
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="append each query result to this file",
    )
    parser.add_argument(
        "--format",
        choices=(FORMAT_TEXT, FORMAT_JSON),
        default=FORMAT_TEXT,
        help="output format (default: text)",
    )
    parser.add_argument(
        "--mode",
        choices=VALID_MODES,
        default=DEFAULT_MODE,
        help="path query mode (default: shortest_distance)",
    )
    parser.add_argument(
        "--max_transfers",
        type=int,
        default=None,
        help="maximum number of transfers allowed",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help="preferred line(s), comma-separated, e.g. 'Line 1'",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="run the data integrity check and exit",
    )
    return parser


def parse_line_preference(value):
    """Split a comma-separated preference string into a list of line names."""
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def run_data_check(manager):
    """Run the integrity check, print results, and return an exit code."""
    issues = manager.check_integrity()
    print(f"Data integrity check: {manager.last_check_result}")
    for issue in issues:
        print(f"  - {issue}")
    return 0 if not issues else 1


def process_query(service, text, config, fmt):
    """Process one 'Start; End' query.

    Returns:
        tuple: (formatted content, Path object)
    """
    start_raw, end_raw = parse_query_input(text)
    path = service.query(start_raw, end_raw, config)
    timestamp = datetime.datetime.now().isoformat(timespec="seconds")
    if fmt == FORMAT_JSON:
        content = format_json(path, config.mode, timestamp)
    else:
        content = format_text(path, config.mode, timestamp)
    return content, path


def run_query_loop(service, config, fmt, output_file, input_func=input):
    """Interactive loop that handles continuous queries until quit/EOF."""
    print("Enter a query as 'Starting Station; Ending Station' (type 'quit' to exit).")
    while True:
        try:
            text = input_func("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        text = text.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            return 0

        try:
            content, path = process_query(service, text, config, fmt)
        except InputFormatError as exc:
            print(f"Error: {exc}")
            continue
        except UnknownStationError as exc:
            print(f"Error: {exc}")
            continue
        except SameStationError as exc:
            print(f"Error: {exc}")
            continue
        except NoPathError:
            print(
                "Error: no route found between these stations under the current "
                "constraints (check --max_transfers and --line_preference)."
            )
            continue
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # pragma: no cover - safety net for the loop
            print(f"Unexpected error while processing query: {exc}")
            continue

        print(content)
        if output_file:
            try:
                Report(fmt, content, output_file).save()
                print(f"Result appended to {output_file}")
            except OSError as exc:
                print(f"Error: cannot write output file: {exc}")


def main(argv=None):
    """Entry point. Returns a process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    manager = DataManager(DATA_FILE_PATH)
    try:
        manager.load()
    except DataError as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_data_check(manager)

    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=parse_line_preference(args.line_preference),
        )
    except ValueError as exc:
        parser.error(str(exc))
        return 2

    service = RouteService(manager.graph)
    return run_query_loop(service, config, args.format, args.output_file)
