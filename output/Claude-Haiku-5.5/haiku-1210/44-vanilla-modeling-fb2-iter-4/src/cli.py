"""Command-line interface: argument parsing, interactive query loop, and data checks."""

import argparse
import sys

from data_checker import DataChecker
from data_loader import DATA_FILE_PATH, load_subway_data
from errors import SubwayError
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig
from query_service import QueryService, parse_query_text
from report import render_result, write_report
from subway_network import SubwayNetwork

OUTPUT_FORMATS = ("text", "json")
EXIT_WORDS = ("q", "quit", "exit")


def build_parser():
    """Create the argument parser for the program."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (interactive CLI)."
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="Append each query result to this file.",
    )
    parser.add_argument(
        "--format",
        dest="fmt",
        choices=OUTPUT_FORMATS,
        default="text",
        help="Output format: text or json (default: text).",
    )
    parser.add_argument(
        "--mode",
        choices=VALID_MODES,
        default=MODE_SHORTEST_DISTANCE,
        help="Path query mode (default: shortest_distance).",
    )
    parser.add_argument(
        "--max_transfers",
        type=int,
        default=None,
        help="Maximum number of allowed transfers.",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help="Preferred line(s), e.g. 'Line 1' or 'Line 1,Line 2'.",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="Run the data integrity check and exit.",
    )
    return parser


def parse_line_preference(value):
    """Split a comma-separated line preference string into a list of line names."""
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def run_query_loop(service, config, fmt, output_file, input_func=input, output_func=print):
    """Run the continuous query loop until the user quits or input ends.

    Each valid query is rendered, printed, and optionally appended to output_file.
    Errors are reported and the loop continues.
    """
    output_func(
        "Beijing Subway fare query system. Enter 'Starting Station; Ending Station' "
        "to query, or 'q' to quit."
    )
    while True:
        try:
            raw = input_func("Query> ")
        except (EOFError, KeyboardInterrupt):
            output_func("")
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break
        try:
            start_raw, end_raw = parse_query_text(text)
            result = service.query(start_raw, end_raw, config)
            content = render_result(result, fmt)
        except SubwayError as exc:
            output_func(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: never crash the interactive loop
            output_func(f"Unexpected error while processing query: {exc}")
            continue
        output_func(content)
        if output_file:
            try:
                write_report(output_file, content)
            except OSError as exc:
                output_func(f"Warning: could not write to '{output_file}': {exc}")


def main(argv=None):
    """Program entry point. Returns a process exit code."""
    args = build_parser().parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        print("Error: --max_transfers must be non-negative", file=sys.stderr)
        return 2

    try:
        network = SubwayNetwork(load_subway_data(DATA_FILE_PATH))
    except SubwayError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        checker = DataChecker(network)
        checker.run()
        print(checker.format_report())
        return 0 if checker.is_passed else 1

    preferred = parse_line_preference(args.line_preference)
    known_lines = set(network.lines())
    for line in preferred:
        if line not in known_lines:
            print(f"Warning: line '{line}' is not a known subway line", file=sys.stderr)

    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    service = QueryService(network)
    run_query_loop(service, config, args.fmt, args.output_file)
    return 0
