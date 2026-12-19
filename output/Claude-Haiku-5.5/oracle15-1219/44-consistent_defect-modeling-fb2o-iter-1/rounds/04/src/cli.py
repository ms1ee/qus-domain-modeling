"""Command-line interface: argument parsing, interactive query loop and error handling."""

import argparse
import sys

from data_loader import DataLoadError
from path_query import PathQueryService, QueryError, parse_query_input
from pathfinding import PathfindingConfig
from report import generate_report, write_report
from subway_network import SubwayNetwork


PROMPT = "Enter 'Starting Station; Ending Station' (or 'q' to quit): "
QUIT_WORDS = ("q", "quit", "exit")


def build_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI).",
    )
    parser.add_argument("--output_file", default=None,
                        help="Export the latest query result to this file.")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="Output format: text or json (default: text).")
    parser.add_argument("--mode", choices=list(PathfindingConfig.MODES),
                        default="shortest_distance",
                        help="Path query mode (default: shortest_distance).")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of transfers allowed.")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line(s), e.g. 'Line 1' or 'Line 1,Line 2'.")
    parser.add_argument("--check_data", action="store_true",
                        help="Run the data integrity check and exit.")
    return parser


def parse_line_preference(value):
    """Split a comma-separated line preference string into a list of names."""
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def run_query_once(service, text, args, output=print):
    """Execute one query and print/export the result.

    Returns:
        bool: True if the query succeeded.
    """
    try:
        start_input, end_input = parse_query_input(text)
        result = service.query(
            start_input,
            end_input,
            mode=args.mode,
            max_transfers=args.max_transfers,
            line_preference=parse_line_preference(args.line_preference),
        )
    except QueryError as exc:
        output(f"Error: {exc}")
        return False
    except Exception as exc:  # defensive: never crash the interactive loop
        output(f"Unexpected error while processing the query: {exc}")
        return False

    if not result.start_exact:
        output(f"Note: '{result.start_input}' matched to nearest station '{result.start_station}'")
    if not result.end_exact:
        output(f"Note: '{result.end_input}' matched to nearest station '{result.end_station}'")

    try:
        report = generate_report(result, args.format)
    except ValueError as exc:
        output(f"Error: {exc}")
        return False

    output(report.content)

    if args.output_file:
        try:
            write_report(report, args.output_file)
            output(f"Result exported to {args.output_file}")
        except OSError as exc:
            output(f"Error: cannot write output file: {exc}")
    return True


def run_interactive(service, args, input_func=input, output=print):
    """Run the continuous query loop until the user quits."""
    while True:
        try:
            text = input_func(PROMPT)
        except (EOFError, KeyboardInterrupt):
            output("")
            break
        stripped = text.strip()
        if stripped.lower() in QUIT_WORDS:
            break
        if not stripped:
            continue
        run_query_once(service, stripped, args, output)
    output("Goodbye.")


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        network = SubwayNetwork()
    except (DataLoadError, KeyError, TypeError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        issues = network.check_integrity()
        if not issues:
            print("Data integrity check passed.")
            return 0
        print(f"Data integrity check found {len(issues)} issue(s):")
        for issue in issues:
            print(f"  - {issue}")
        return 1

    preferences = parse_line_preference(args.line_preference)
    for line in preferences:
        if not network.line_exists(line):
            print(f"Warning: line preference '{line}' is not a known line.")

    service = PathQueryService(network)
    run_interactive(service, args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
