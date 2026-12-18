"""Command-line interface for the Beijing Subway fare calculation system.

Supports one-shot options (``--check_data``), continuous interactive queries in
the form ``Starting Station; Ending Station``, and file export of results.
"""

import argparse

from data_loader import DataLoadError, load_subway_data
from data_manager import check_data_integrity
from models import SubwayNetwork
from path_reporter import FORMAT_TEXT, SUPPORTED_FORMATS, generate_report, write_report
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES
from route_planner import RoutePlanningError, plan_route

FORMAT_ERROR_MESSAGE = (
    "Input format incorrect, please use 'Starting Station; Ending Station' format"
)
EXIT_COMMANDS = ("quit", "exit", "q")

EXIT_OK = 0
EXIT_DATA_ERROR = 1
EXIT_USAGE_ERROR = 2


class QueryInputError(Exception):
    """Raised when user input for a query is invalid."""


def build_parser():
    """Create the argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation and route query system.",
    )
    parser.add_argument("--output_file", default=None,
                        help="Write the latest query result to this file.")
    parser.add_argument("--format", choices=SUPPORTED_FORMATS, default=FORMAT_TEXT,
                        help="Output format: text or json (default: text).")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="Path query mode (default: shortest_distance).")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of line transfers allowed.")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line(s), e.g. 'Line 1' or 'Line 1,Line 2'.")
    parser.add_argument("--check_data", action="store_true",
                        help="Run data integrity checks and exit.")
    return parser


def parse_args(argv=None):
    """Parse command-line arguments and validate simple constraints."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")
    return args


def parse_query_text(text):
    """Split a query of the form ``Starting Station; Ending Station``.

    Returns:
        tuple: ``(starting_raw, ending_raw)`` with surrounding whitespace removed.

    Raises:
        QueryInputError: If the format is wrong.
    """
    if text.count(";") != 1:
        raise QueryInputError(FORMAT_ERROR_MESSAGE)
    start_raw, end_raw = (part.strip() for part in text.split(";"))
    if not start_raw or not end_raw:
        raise QueryInputError(FORMAT_ERROR_MESSAGE)
    return start_raw, end_raw


def resolve_station(network, raw, role):
    """Standardise a station name, raising a clear error if it does not exist."""
    official = network.standardize_name(raw)
    if official is None:
        raise QueryInputError(
            f"{role} station '{raw}' does not exist, please check the station name"
        )
    return official


def resolve_query(network, text):
    """Validate a query string and return the official ``(start, end)`` names."""
    start_raw, end_raw = parse_query_text(text)
    start = resolve_station(network, start_raw, "Starting")
    end = resolve_station(network, end_raw, "Ending")
    if start == end:
        raise QueryInputError("Starting station cannot be the same as the ending station")
    return start, end


def parse_line_preference(value, network):
    """Parse and validate the ``--line_preference`` value.

    Returns:
        list: Official line names (may be empty).

    Raises:
        QueryInputError: If a line name is unknown.
    """
    if not value:
        return []
    known = {line.casefold(): line for line in network.line_names()}
    preferred = []
    for part in value.split(","):
        name = part.strip()
        if not name:
            continue
        official = known.get(" ".join(name.split()).casefold())
        if official is None:
            raise QueryInputError(f"Unknown line '{name}' in --line_preference")
        if official not in preferred:
            preferred.append(official)
    return preferred


def execute_query(network, text, args, preferred_lines):
    """Run one query end to end and return ``(result, report)``.

    Raises:
        QueryInputError: For invalid input.
        RoutePlanningError: If the route cannot be planned or priced.
    """
    start, end = resolve_query(network, text)
    result = plan_route(
        network,
        start,
        end,
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred_lines,
    )
    report = generate_report(result, args.format)
    return result, report


def run_interactive(network, args, preferred_lines, input_func=input, output_func=print):
    """Run the continuous query loop until the user quits or input ends.

    Returns:
        int: Exit code.
    """
    output_func("Beijing Subway Fare Calculation System")
    output_func("Enter a query as 'Starting Station; Ending Station' (or 'quit' to exit).")

    while True:
        try:
            raw = input_func("Query> ")
        except (EOFError, KeyboardInterrupt):
            output_func("")
            break

        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break

        try:
            result, report = execute_query(network, text, args, preferred_lines)
        except QueryInputError as exc:
            output_func(f"Error: {exc}")
            continue
        except RoutePlanningError as exc:
            output_func(f"Error: {exc}")
            continue
        except Exception as exc:  # pragma: no cover - safety net for unexpected failures
            output_func(f"Error: unexpected failure while processing query: {exc}")
            continue

        output_func(report.content)

        if args.output_file:
            try:
                write_report(report, args.output_file)
                output_func(f"Report saved to {args.output_file}")
            except OSError as exc:
                output_func(f"Error: cannot write output file: {exc}")
    return EXIT_OK


def main(argv=None):
    """Program entry point.

    Returns:
        int: Process exit code.
    """
    args = parse_args(argv)

    try:
        data = load_subway_data()
        network = SubwayNetwork.from_data(data, data_source="subway_data.json")
    except (DataLoadError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}")
        return EXIT_DATA_ERROR

    if args.check_data:
        report = check_data_integrity(network)
        print(report.render())
        return EXIT_OK if report.is_ok else EXIT_DATA_ERROR

    try:
        preferred_lines = parse_line_preference(args.line_preference, network)
    except QueryInputError as exc:
        print(f"Error: {exc}")
        return EXIT_USAGE_ERROR

    return run_interactive(network, args, preferred_lines)
