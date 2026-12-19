"""
Command-line interface for the Beijing Subway fare calculation system.
"""

import argparse
import sys

from data_loader import DATA_FILE_PATH
from data_manager import DataManager, SEVERITY_ERROR
from pathfinding import PathfindingConfig, VALID_MODES
from query import QueryError, execute_query, parse_query_input, INPUT_FORMAT_MESSAGE
from report import export_report

EXIT_WORDS = ("quit", "exit", "q")


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(description="Beijing Subway fare calculation system")
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", dest="fmt", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default="comprehensive",
                        help="path query mode (default: comprehensive)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), comma separated, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser


def run_data_check(manager: DataManager) -> int:
    """Print integrity check results. Returns 1 if any error was found, otherwise 0."""
    issues = manager.check()
    if not issues:
        print("Data integrity check passed: no issues found.")
        return 0
    for severity, message in issues:
        print(f"[{severity}] {message}")
    errors = sum(1 for severity, _ in issues if severity == SEVERITY_ERROR)
    print(f"Data check finished: {len(issues)} issue(s), {errors} error(s).")
    return 1 if errors else 0


def main(argv=None) -> int:
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        manager = DataManager(path=DATA_FILE_PATH)
    except (OSError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_data_check(manager)

    preferred = [item.strip() for item in args.line_preference.split(",") if item.strip()] \
        if args.line_preference else []
    config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers, preferred_lines=preferred)
    try:
        config.validate()
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    network = manager.network
    print("Beijing Subway Fare Calculation System")
    print(f"Enter a query as 'Starting Station; Ending Station' (or 'quit' to exit).")

    while True:
        try:
            line = input("\nQuery> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break

        text = line.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break

        try:
            start_input, end_input = parse_query_input(text)
            result = execute_query(network, start_input, end_input, config)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: never let one query crash the session
            print(f"Unexpected error while processing query: {exc}")
            continue

        try:
            report = export_report(result, args.fmt, args.output_file)
        except (ValueError, OSError) as exc:
            print(f"Error: failed to produce report: {exc}")
            continue

        print()
        print(report["content"])
        if args.output_file:
            print(f"\nResult appended to {args.output_file}")

    print("Goodbye.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
