"""Command-line interface for the Beijing Subway fare calculation system."""
import argparse
import sys

from data_loader import load_subway_data
from data_manager import DataManager
from network import SubwayNetwork
from path_report import export_report, format_result
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES
from route_service import QueryError, plan_route, resolve_query

PROMPT = "Enter query (Starting Station; Ending Station, or 'q' to quit): "
EXIT_COMMANDS = ("q", "quit", "exit")


def _non_negative_int(value):
    """argparse type: a non-negative integer."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: '{value}'") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value must be a non-negative integer")
    return number


def parse_line_preferences(value):
    """Split a comma-separated line preference string into a list of line names."""
    if not value:
        return []
    normalized = value.replace("\uff0c", ",")
    return [item.strip() for item in normalized.split(",") if item.strip()]


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (Dijkstra-based route planning)."
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="Append query results to this file in addition to printing them.",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format: 'text' (console report) or 'json' (structured data).",
    )
    parser.add_argument(
        "--mode",
        choices=VALID_MODES,
        default=MODE_SHORTEST_DISTANCE,
        help="Path query mode: shortest_distance, least_transfer or comprehensive.",
    )
    parser.add_argument(
        "--max_transfers",
        type=_non_negative_int,
        default=None,
        help="Maximum number of transfers allowed in a route.",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help="Preferred line(s), e.g. \"Line 1\" or \"Line 1,Line 2\".",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="Execute the data integrity check, print the report and exit.",
    )
    return parser


def run_data_check(network):
    """Run the integrity check and print the report. Returns the process exit code."""
    report = DataManager(network).check_integrity()
    print(report.format())
    return 0 if report.is_ok else 1


def run_interactive(network, args):
    """Run the continuous query loop. Returns the process exit code."""
    preferred = parse_line_preferences(args.line_preference)
    known_lines = set(network.all_lines())
    for line in preferred:
        if line not in known_lines:
            print(f"Warning: line '{line}' is not a known subway line in the data.")

    print("=" * 60)
    print("Beijing Subway Fare Calculation System")
    print(f"Mode: {args.mode}")
    print("Enter 'Starting Station; Ending Station' to query. Enter 'q' to quit.")
    print("=" * 60)

    while True:
        try:
            raw = input(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break

        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break

        try:
            start, end = resolve_query(network, text)
            result = plan_route(
                network,
                start,
                end,
                mode=args.mode,
                max_transfers=args.max_transfers,
                line_preference=preferred,
            )
            output = format_result(result, args.format)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # Defensive catch so the loop keeps running.
            print(f"Unexpected error while processing the query: {exc}")
            continue

        print(output)

        if args.output_file:
            try:
                export_report(output, args.output_file)
                print(f"Result appended to {args.output_file}")
            except OSError as exc:
                print(f"Failed to export result: {exc}")

    print("Goodbye.")
    return 0


def main(argv=None):
    """Program entry. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        data = load_subway_data()
        network = SubwayNetwork(data)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_data_check(network)

    return run_interactive(network, args)
