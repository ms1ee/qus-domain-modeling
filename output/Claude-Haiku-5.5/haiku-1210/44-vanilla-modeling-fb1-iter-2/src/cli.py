"""Command-line interface: argument parsing, input validation and the
continuous query loop.
"""

import argparse
import sys

from data_manager import DataManager
from integrity import DataIntegrityChecker
from models import InvalidInputError, SubwayError, normalize_name
from pathfinding import SUPPORTED_MODES
from report import export_to_file, render
from route_service import RouteService

FORMAT_ERROR = "Input format incorrect, please use 'Starting Station; Ending Station' format"
PROMPT = "Enter query as 'Starting Station; Ending Station' (or 'quit' to exit): "
EXIT_WORDS = {"quit", "exit", "q"}


def _non_negative_int(value):
    """argparse type: parse a non-negative integer."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: '{value}'") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value must be non-negative")
    return number


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (interactive CLI)."
    )
    parser.add_argument("--output_file", default=None,
                        help="export the latest query result to this file")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(SUPPORTED_MODES), default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), comma separated, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def parse_query(text):
    """Split 'Starting Station; Ending Station' into two names.

    Raises:
        InvalidInputError: If the format is wrong.
    """
    if text is None:
        raise InvalidInputError(FORMAT_ERROR)
    parts = str(text).replace("\uff1b", ";").split(";")
    if len(parts) != 2:
        raise InvalidInputError(FORMAT_ERROR)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InvalidInputError(FORMAT_ERROR)
    return start, end


def parse_line_preference(value):
    """Convert the --line_preference value into a list of line names."""
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def run_cli(argv=None, input_func=input):
    """Run the CLI. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        manager = DataManager()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Error: failed to load subway data: {exc}")
        return 1

    if args.check_data:
        checker = DataIntegrityChecker(manager)
        passed = checker.run()
        print(checker.report_text())
        return 0 if passed else 1

    preferred = parse_line_preference(args.line_preference)
    if preferred:
        known = {normalize_name(line) for line in manager.lines()}
        for line in preferred:
            if normalize_name(line) not in known:
                print(f"Warning: line '{line}' is not a known subway line")

    service = RouteService(manager)
    print("Beijing Subway Fare Calculation System")
    print("Type 'Starting Station; Ending Station' to query, or 'quit' to exit.")

    while True:
        try:
            raw = input_func(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = (raw or "").strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break

        try:
            start, end = parse_query(text)
            result = service.query(
                start,
                end,
                mode=args.mode,
                max_transfers=args.max_transfers,
                line_preference=preferred,
            )
        except SubwayError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: never crash the query loop
            print(f"Error: unexpected failure while processing the query: {exc}")
            continue

        try:
            content = render(result, args.format)
        except Exception as exc:
            print(f"Error: failed to format the result: {exc}")
            continue
        print(content)

        if args.output_file:
            try:
                saved = export_to_file(content, args.output_file)
                print(f"Result exported to {saved}")
            except OSError as exc:
                print(f"Error: failed to write output file: {exc}")

    print("Goodbye.")
    return 0


if __name__ == "__main__":
    sys.exit(run_cli())
