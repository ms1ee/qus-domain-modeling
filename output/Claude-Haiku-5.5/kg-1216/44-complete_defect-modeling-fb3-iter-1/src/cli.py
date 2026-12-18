"""Command-line interface: argument parsing, input validation, and continuous query loop."""

import argparse

from data_loader import DATA_FILE_PATH
from data_manager import DataManager
from errors import (
    DataError,
    InputFormatError,
    SameStationError,
    SubwayError,
    UnknownStationError,
)
from pathfinding import MODE_SHORTEST_DISTANCE, SUPPORTED_MODES
from planner import RoutePlanner
from report import build_report, write_report

QUERY_SEPARATOR = ";"
EXIT_COMMANDS = ("quit", "exit", "q")
PROMPT = "Enter query ('Starting Station; Ending Station', or 'quit' to exit): "


def _non_negative_int(text):
    try:
        value = int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if value < 0:
        raise argparse.ArgumentTypeError("must not be negative")
    return value


def build_arg_parser():
    """Create the argument parser for the program."""
    parser = argparse.ArgumentParser(
        prog="beijing_subway_fare",
        description="Beijing Subway fare calculation system (Dijkstra-based route search).",
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="write the result of each query to this file (overwritten per query)",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="output format: text or json (default: text)",
    )
    parser.add_argument(
        "--mode",
        choices=SUPPORTED_MODES,
        default=MODE_SHORTEST_DISTANCE,
        help="path query mode (default: shortest_distance)",
    )
    parser.add_argument(
        "--max_transfers",
        type=_non_negative_int,
        default=None,
        help="maximum number of allowed transfers",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help="preferred line(s), e.g. 'Line 1' or 'Line 1, Line 2'",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="run the data integrity check and exit",
    )
    return parser


def parse_query(text):
    """Split 'Starting Station; Ending Station' into two raw station names."""
    normalized = text.replace("\uff1b", QUERY_SEPARATOR)  # accept full-width semicolon
    parts = normalized.split(QUERY_SEPARATOR)
    if len(parts) != 2:
        raise InputFormatError()
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError()
    return start, end


def resolve_station(network, raw_name, role):
    """Standardize a raw station name against the official station list."""
    name = network.standardize(raw_name)
    if name is None:
        raise UnknownStationError(role, raw_name)
    return name


def answer_query(planner, network, text, args):
    """Validate a query string, plan the route, and build the report."""
    start_raw, end_raw = parse_query(text)
    start = resolve_station(network, start_raw, "Starting")
    end = resolve_station(network, end_raw, "Ending")
    if start == end:
        raise SameStationError()
    route = planner.plan(
        start,
        end,
        mode=args.mode,
        max_transfers=args.max_transfers,
        line_preference=args.line_preference,
    )
    query_info = {
        "max_transfers": args.max_transfers,
        "line_preference": args.line_preference,
    }
    return build_report(route, args.format, query_info)


def run_check_data(path=DATA_FILE_PATH):
    """Execute the data integrity check and report the findings. Returns an exit code."""
    manager = DataManager(path)
    issues = manager.check_integrity()
    if not issues:
        print("Data integrity check passed: no issues found.")
        return 0
    for issue in issues:
        print(issue)
    error_count = sum(1 for issue in issues if issue.startswith("ERROR"))
    warning_count = len(issues) - error_count
    print(f"Data integrity check finished: {error_count} error(s), {warning_count} warning(s).")
    return 1 if error_count else 0


def run_interactive(network, args, input_func=input):
    """Continuous query loop. Returns the process exit code."""
    planner = RoutePlanner(network)
    while True:
        try:
            raw = input_func(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break
        try:
            report = answer_query(planner, network, text, args)
        except SubwayError as exc:
            print(f"Error: {exc}")
            continue
        except (ValueError, ArithmeticError) as exc:
            print(f"Error: unable to process query: {exc}")
            continue
        except Exception as exc:  # defensive: never let one query terminate the session
            print(f"Error: unexpected failure while processing query: {exc}")
            continue

        print(report.content)
        if args.output_file:
            try:
                write_report(report, args.output_file)
                print(f"Report saved to {args.output_file}")
            except OSError as exc:
                print(f"Error: cannot write output file '{args.output_file}': {exc}")
        print()
    return 0


def main(argv=None):
    """Entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.check_data:
        try:
            return run_check_data(DATA_FILE_PATH)
        except DataError as exc:
            print(f"Error: {exc}")
            return 1

    try:
        manager = DataManager(DATA_FILE_PATH)
        network = manager.network
    except DataError as exc:
        print(f"Error: {exc}")
        return 1

    for warning in network.warnings:
        print(f"Data warning: {warning}")
    if args.line_preference:
        for line in [part.strip() for part in args.line_preference.split(",") if part.strip()]:
            if line not in network.line_stations:
                print(f"Warning: line preference '{line}' is not a known line")

    print("Beijing Subway Fare Calculation System")
    print("Enter 'Starting Station; Ending Station' to query a route (type 'quit' to exit).")
    return run_interactive(network, args)
