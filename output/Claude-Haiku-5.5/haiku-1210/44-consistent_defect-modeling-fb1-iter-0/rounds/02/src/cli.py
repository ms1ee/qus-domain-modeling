"""
Command-line interface for the Beijing Subway fare calculation system.

Supports one-shot configuration through command-line arguments and a
continuous interactive query loop.
"""

import argparse

from data_loader import DataLoadError
from data_manager import DataManager
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES
from query_service import QueryError, QueryService, parse_query
from reporter import format_json, format_text, write_output

EXIT_COMMANDS = ("q", "quit", "exit")


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI)."
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser


def _print_banner(args):
    print("Beijing Subway Fare Calculation System")
    print("Enter a query as 'Starting Station; Ending Station' (or 'q' to quit).")
    print(f"Mode: {args.mode} | Format: {args.format}")
    if args.max_transfers is not None:
        print(f"Max transfers: {args.max_transfers}")
    if args.line_preference:
        print(f"Line preference: {args.line_preference}")
    print()


def run_query_loop(service, args):
    """Run the continuous query loop until the user quits."""
    while True:
        try:
            text = input("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break

        text = text.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break

        try:
            start_raw, end_raw = parse_query(text)
            result = service.query(start_raw, end_raw, mode=args.mode)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: never crash the interactive loop
            print(f"Error: unexpected failure while calculating route: {exc}")
            continue

        content = format_json(result) if args.format == "json" else format_text(result)
        print(content)

        if args.output_file:
            try:
                write_output(content, args.output_file)
                print(f"Result appended to {args.output_file}")
            except OSError as exc:
                print(f"Error: cannot write output file: {exc}")
        print()


def main(argv=None):
    """
    Entry point of the CLI.

    Returns:
        int: Process exit code (0 on success, 1 on failure).
    """
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must not be negative")

    manager = DataManager()
    try:
        network = manager.load()
    except DataLoadError as exc:
        print(f"Error: {exc}")
        return 1

    if args.check_data:
        issues = manager.check_integrity()
        if not issues:
            print("Data integrity check passed.")
            return 0
        print(f"Data integrity check found {len(issues)} issue(s):")
        for issue in issues:
            print(f"  - {issue}")
        return 1

    try:
        service = QueryService(network, max_transfers=args.max_transfers,
                               line_preference=args.line_preference)
    except QueryError as exc:
        print(f"Error: {exc}")
        return 1

    _print_banner(args)
    run_query_loop(service, args)
    print("Goodbye.")
    return 0
