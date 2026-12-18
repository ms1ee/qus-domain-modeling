"""Command-line interface: argument parsing, query input validation and the query loop."""

import argparse
import sys

from data_manager import DataManager
from network import SubwayNetwork
from pathfinding import (DEFAULT_MAX_TRANSFERS, VALID_MODES, MODE_SHORTEST_DISTANCE,
                         NoRouteError, PathCalculationError, PathfindingConfig,
                         RoutePlanner)
from fare_calculator import FareCalculationError
from reporting import REPORT_FORMAT_TEXT, REPORT_FORMATS, build_report, write_report

EXIT_OK = 0
EXIT_DATA_ERROR = 1
EXIT_USAGE_ERROR = 2

QUERY_FORMAT_HINT = ("Input format incorrect, please use 'Starting Station; Ending Station' format")
QUIT_WORDS = ("quit", "exit", "q")


class QueryInputError(ValueError):
    """Raised when user input is malformed or refers to invalid stations."""


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (Dijkstra-based route planning).")
    parser.add_argument("--output_file", default=None,
                        help="Append query results to this file.")
    parser.add_argument("--format", dest="format", choices=REPORT_FORMATS,
                        default=REPORT_FORMAT_TEXT,
                        help="Output format: text or json (default: text).")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="Path query mode (default: shortest_distance).")
    parser.add_argument("--max_transfers", type=int, default=DEFAULT_MAX_TRANSFERS,
                        help=f"Maximum number of transfers (default: {DEFAULT_MAX_TRANSFERS}).")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line, e.g. 'Line 1'.")
    parser.add_argument("--check_data", action="store_true",
                        help="Run the data integrity check and exit.")
    return parser


def parse_query_text(text):
    """Split 'Starting Station; Ending Station' into two raw names.

    Raises:
        QueryInputError: If the format is incorrect.
    """
    if text.count(";") != 1:
        raise QueryInputError(QUERY_FORMAT_HINT)
    start_raw, end_raw = (part.strip() for part in text.split(";"))
    if not start_raw or not end_raw:
        raise QueryInputError(QUERY_FORMAT_HINT)
    return start_raw, end_raw


def resolve_query(network, text):
    """Validate a query string and return the canonical (start, end) station names.

    Raises:
        QueryInputError: On format, existence or logical errors.
    """
    start_raw, end_raw = parse_query_text(text)
    start = network.resolve_station_name(start_raw)
    if start is None:
        raise QueryInputError(f"Starting station '{start_raw}' does not exist, "
                              "please check the station name")
    end = network.resolve_station_name(end_raw)
    if end is None:
        raise QueryInputError(f"Ending station '{end_raw}' does not exist, "
                              "please check the station name")
    if start == end:
        raise QueryInputError("Starting station cannot be the same as the ending station")
    return start, end


def resolve_line_preference(network, value):
    """Return the canonical line name for a user-supplied line preference.

    Accepts 'Line 1', 'line 1' or just '1'.

    Raises:
        QueryInputError: If the line is unknown.
    """
    known = network.all_lines()
    wanted = SubwayNetwork.normalize(value)
    for line in known:
        if SubwayNetwork.normalize(line) == wanted:
            return line
    for line in known:
        if SubwayNetwork.normalize(f"Line {value}") == SubwayNetwork.normalize(line):
            return line
    raise QueryInputError(f"Unknown line preference '{value}'. "
                          f"Known lines: {', '.join(known)}")


def print_integrity_report(issues, passed, out=sys.stdout):
    """Print the integrity check results."""
    if not issues:
        print("No issues found.", file=out)
    for level, message in issues:
        print(f"[{level}] {message}", file=out)
    errors = sum(1 for level, _ in issues if level == "ERROR")
    warnings = len(issues) - errors
    print(f"Summary: {errors} error(s), {warnings} warning(s)", file=out)
    print("Data integrity check PASSED" if passed else "Data integrity check FAILED", file=out)


def run_query(planner, network, text, config, args, out=sys.stdout):
    """Execute one query and print/export the result. Returns True on success."""
    try:
        start, end = resolve_query(network, text)
    except QueryInputError as exc:
        print(f"Error: {exc}", file=out)
        return False

    try:
        route = planner.plan(start, end, config)
    except NoRouteError as exc:
        print(f"Error: {exc}", file=out)
        return False
    except PathCalculationError as exc:
        print(f"Path calculation error: {exc}", file=out)
        return False
    except FareCalculationError as exc:
        print(f"Fare calculation error: {exc}", file=out)
        return False
    except ValueError as exc:
        print(f"Error: {exc}", file=out)
        return False
    except Exception as exc:  # last-resort guard so the session keeps running
        print(f"Unexpected error while planning the route: {exc}", file=out)
        return False

    try:
        report = build_report(route, args.format)
    except Exception as exc:
        print(f"Report generation error: {exc}", file=out)
        return False

    print(report.content, file=out)

    if args.output_file:
        try:
            write_report(report, args.output_file)
            print(f"Report appended to {args.output_file}", file=out)
        except OSError as exc:
            print(f"Could not write output file: {exc}", file=out)
            return False
    return True


def run_interactive(args, network, config, input_func=input, out=sys.stdout):
    """Run the continuous query loop until the user quits or input ends."""
    planner = RoutePlanner(network)
    print("Beijing Subway fare calculator. Enter 'Starting Station; Ending Station'.",
          file=out)
    print("Type 'quit' to exit.", file=out)
    while True:
        try:
            text = input_func("Query> ")
        except (EOFError, KeyboardInterrupt):
            print(file=out)
            break
        text = text.strip()
        if not text:
            continue
        if text.lower() in QUIT_WORDS:
            break
        run_query(planner, network, text, config, args, out)
    print("Goodbye.", file=out)


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    manager = DataManager()
    try:
        network = manager.load()
    except (OSError, ValueError) as exc:
        print(f"Failed to load subway data: {exc}")
        return EXIT_DATA_ERROR

    if args.check_data:
        issues = manager.check_integrity()
        print_integrity_report(issues, manager.last_check_passed)
        return EXIT_OK if manager.last_check_passed else EXIT_DATA_ERROR

    preferred = []
    if args.line_preference:
        try:
            preferred = [resolve_line_preference(network, args.line_preference)]
        except QueryInputError as exc:
            print(f"Error: {exc}")
            return EXIT_USAGE_ERROR

    try:
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                                   preferred_lines=preferred)
    except ValueError as exc:
        print(f"Error: {exc}")
        return EXIT_USAGE_ERROR

    run_interactive(args, network, config)
    return EXIT_OK
