"""Command-line interface for the Beijing Subway fare calculation system.

Supports one-shot integrity checks (--check_data) and an interactive,
continuous query loop. Query results can be printed as text or JSON and
optionally exported to a file.
"""
import argparse
import sys

from data_integrity import check_network
from data_loader import DATA_FILE_PATH
from path_report import FORMAT_JSON, FORMAT_TEXT, render_report, write_report
from pathfinding import MODE_SHORTEST_DISTANCE, SUPPORTED_MODES, PathfindingConfig
from query_service import PathQueryService, QueryError, parse_query_text
from subway_network import SubwayNetwork

EXIT_WORDS = ("q", "quit", "exit")
PROMPT = "Enter query as 'Starting Station; Ending Station' (or 'q' to quit): "


def build_arg_parser():
    """Create the argparse parser describing all supported options."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway shortest-path and fare calculator.",
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="Export query results to this file (text is appended; "
             "JSON is written as JSON Lines, one record per query).",
    )
    parser.add_argument(
        "--format",
        dest="output_format",
        choices=(FORMAT_TEXT, FORMAT_JSON),
        default=FORMAT_TEXT,
        help="Output format: 'text' (default) or 'json'.",
    )
    parser.add_argument(
        "--mode",
        choices=SUPPORTED_MODES,
        default=MODE_SHORTEST_DISTANCE,
        help="Path query mode (default: shortest_distance).",
    )
    parser.add_argument(
        "--max_transfers",
        type=int,
        default=None,
        help="Maximum number of line transfers allowed in a route.",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help="Preferred line name, e.g. 'Line 1'. Other lines are penalised.",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="Run the data integrity check, print the report and exit.",
    )
    return parser


def execute_query(service, text, config, output_format, output_file):
    """Run one query, print the report and optionally export it.

    Returns True on success, False when an error was reported.
    """
    try:
        start_name, end_name = parse_query_text(text)
        result = service.query(start_name, end_name, config)
        report = render_report(result, output_format)
    except QueryError as exc:
        print(f"Error: {exc}")
        return False
    except Exception as exc:  # defensive: never crash the interactive loop
        print(f"Error: unexpected failure while processing query: {exc}")
        return False

    print(report.content)

    if output_file:
        try:
            write_report(report, output_file)
        except OSError as exc:
            print(f"Error: cannot write output file '{output_file}': {exc}")
            return False
        print(f"Result exported to {output_file}")
    return True


def run_interactive(service, config, output_format, output_file, input_func=input):
    """Continuously read and answer queries until the user quits."""
    print("Beijing Subway Fare Calculation System")
    print("Type a query like 'Starting Station; Ending Station'. Type 'q' to quit.")
    while True:
        try:
            text = input_func(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        stripped = text.strip()
        if not stripped:
            continue
        if stripped.lower() in EXIT_WORDS:
            break
        execute_query(service, stripped, config, output_format, output_file)
        print()
    print("Goodbye.")


def main(argv=None, input_func=input):
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        network = SubwayNetwork(DATA_FILE_PATH)
    except (OSError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = check_network(network)
        print(report.format())
        return 0 if report.passed else 1

    if args.line_preference and args.line_preference not in network.line_names():
        parser.error(f"unknown line '{args.line_preference}'; known lines: "
                     f"{', '.join(network.line_names())}")

    preferred = [args.line_preference] if args.line_preference else []
    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except ValueError as exc:
        parser.error(str(exc))
        return 2

    service = PathQueryService(network)
    run_interactive(service, config, args.output_format, args.output_file, input_func)
    return 0


if __name__ == "__main__":
    sys.exit(main())
