"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
from typing import List, Optional, Tuple

from data_loader import DATA_FILE_PATH, load_subway_data
from data_manager import DataManager
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES
from query_service import QueryError, QueryService
from report import FORMAT_TEXT, SUPPORTED_FORMATS, build_report, write_report

EXIT_COMMANDS = {"exit", "quit", "q"}
INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class InputFormatError(Exception):
    """The user's query line does not follow the 'Start; End' format."""


def parse_query_input(text: str) -> Tuple[str, str]:
    """Split 'Starting Station; Ending Station' into its two names.

    Raises:
        InputFormatError: if the separator is missing or a name is empty.
    """
    parts = text.split(";")
    if len(parts) != 2:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    return start, end


def non_negative_int(value: str) -> int:
    """argparse type helper for non-negative integers."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"'{value}' is not an integer") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value must not be negative")
    return number


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (interactive CLI).",
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="append each query result to this file (JSON results are appended as documents)",
    )
    parser.add_argument(
        "--format",
        choices=list(SUPPORTED_FORMATS),
        default=FORMAT_TEXT,
        help="output format: text or json (default: text)",
    )
    parser.add_argument(
        "--mode",
        choices=list(VALID_MODES),
        default=MODE_SHORTEST_DISTANCE,
        help="path query mode (default: shortest_distance)",
    )
    parser.add_argument(
        "--max_transfers",
        type=non_negative_int,
        default=None,
        help="maximum number of allowed transfers",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help="preferred line name, e.g. 'Line 1'",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="run the data integrity check and exit",
    )
    return parser


def run_query_loop(service: QueryService, args: argparse.Namespace) -> None:
    """Interactive loop: read, validate, query, print and optionally export."""
    print("Enter a query as 'Starting Station; Ending Station' (type 'exit' to quit).")
    while True:
        try:
            raw = input("> ")
        except EOFError:
            print()
            break

        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break

        try:
            start, end = parse_query_input(text)
            result = service.run_query(
                start,
                end,
                mode=args.mode,
                max_transfers=args.max_transfers,
                line_preference=args.line_preference,
            )
        except (InputFormatError, QueryError) as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive catch-all so the session keeps running
            print(f"Unexpected error while processing the query: {exc}")
            continue

        try:
            report = build_report(result, args.format, args.output_file)
        except ValueError as exc:
            print(f"Error: {exc}")
            continue

        print(report.content)
        if args.output_file:
            try:
                path = write_report(report, args.output_file)
                print(f"Result appended to {path}")
            except (OSError, ValueError) as exc:
                print(f"Error: could not write output file: {exc}")


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except (OSError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}")
        return 1

    manager = DataManager(data)

    if args.check_data:
        report = manager.check_integrity()
        print(report.format())
        return 0 if report.is_ok else 1

    try:
        network = manager.build_network()
    except ValueError as exc:
        print(f"Error: subway network could not be built: {exc}")
        return 1

    if args.line_preference and args.line_preference not in network.lines:
        print(f"Error: line '{args.line_preference}' does not exist")
        return 2

    service = QueryService(network)
    try:
        run_query_loop(service, args)
    except KeyboardInterrupt:
        print("\nInterrupted. Exiting.")
    print("Goodbye.")
    return 0
