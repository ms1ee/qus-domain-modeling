"""Command-line interface of the Beijing Subway fare calculation system."""

import argparse
import re
import sys

from data_checker import ERROR_PREFIX, check_data, format_check_report
from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from path_report import FORMAT_JSON, FORMAT_TEXT, render_result
from pathfinding import MODE_COMPREHENSIVE, VALID_MODES, PathfindingConfig
from query_service import QueryError, SubwayRouter
from subway_network import SubwayNetwork, UnknownStationError

INPUT_FORMAT_MESSAGE = (
    "Input format incorrect, please use 'Starting Station; Ending Station' format"
)
EXIT_COMMANDS = ("quit", "exit", "q")
_SEPARATOR = re.compile(r"[;；,，]")


class InputFormatError(ValueError):
    """Raised when the query text does not follow the 'Starting Station; Ending Station' format."""


def parse_query_input(text):
    """Split a query line into (starting station, ending station) text.

    Accepts ';' or ',' (including full-width variants) as separator.

    Raises:
        InputFormatError: if the text does not contain exactly two non-empty parts.
    """
    parts = _SEPARATOR.split(text)
    if len(parts) != 2:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    return start, end


def parse_line_preference(text):
    """Parse a comma-separated list of preferred line names."""
    if not text:
        return []
    return [part.strip() for part in text.split(",") if part.strip()]


def resolve_query_stations(network, start_name, end_name):
    """Validate and standardise both station names.

    Raises:
        QueryError: if a station does not exist or both are the same station.
    """
    try:
        start = network.resolve_station(start_name)
    except UnknownStationError as exc:
        raise QueryError(
            f"Starting station '{start_name}' does not exist, please check the station name"
        ) from exc
    try:
        end = network.resolve_station(end_name)
    except UnknownStationError as exc:
        raise QueryError(
            f"Ending station '{end_name}' does not exist, please check the station name"
        ) from exc
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")
    return start, end


def write_output_file(path, content):
    """Write report content to a UTF-8 text file."""
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n")


def execute_query(router, network, text, config, fmt, output_file):
    """Run one query from raw user text, print the report and optionally export it.

    Returns True on success, False on any reported error.
    """
    try:
        start_name, end_name = parse_query_input(text)
        start, end = resolve_query_stations(network, start_name, end_name)
        result = router.query(start, end, config)
    except InputFormatError as exc:
        print(f"Error: {exc}")
        return False
    except QueryError as exc:
        print(f"Error: {exc}")
        return False
    except Exception as exc:  # defensive: never crash the interactive session
        print(f"Error: unexpected failure while calculating the route: {exc}")
        return False

    content = render_result(result, fmt)
    print(content)
    if output_file:
        try:
            write_output_file(output_file, content)
            print(f"Result exported to {output_file}")
        except OSError as exc:
            print(f"Error: cannot write output file '{output_file}': {exc}")
            return False
    return True


def interactive_session(router, network, config, fmt, output_file):
    """Read queries from standard input until the user quits or input ends."""
    print("Beijing Subway fare calculator.")
    print("Enter 'Starting Station; Ending Station' to query, or 'quit' to exit.")
    while True:
        try:
            text = input("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        stripped = text.strip()
        if not stripped:
            continue
        if stripped.lower() in EXIT_COMMANDS:
            break
        execute_query(router, network, stripped, config, fmt, output_file)
    print("Goodbye.")


def build_arg_parser():
    """Create the argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (Dijkstra-based route search)."
    )
    parser.add_argument("--output_file", default=None,
                        help="export the query result to this file")
    parser.add_argument("--format", choices=[FORMAT_TEXT, FORMAT_JSON], default=FORMAT_TEXT,
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_COMPREHENSIVE,
                        help="path query mode (default: comprehensive)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of line changes allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), comma-separated, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    parser.add_argument("--query", default=None,
                        help="run one query 'Starting Station; Ending Station' and exit")
    return parser


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except DataLoadError as exc:
        print(f"Error: {exc}")
        return 1

    if args.check_data:
        issues = check_data(data)
        print(format_check_report(issues))
        has_errors = any(issue.startswith(ERROR_PREFIX) for issue in issues)
        return 1 if has_errors else 0

    try:
        network = SubwayNetwork.from_data(data)
    except Exception as exc:  # defensive: malformed dataset content
        print(f"Error: cannot build the subway network: {exc}")
        return 1
    for warning in network.load_warnings:
        print(f"Warning: {warning}")

    preferred = parse_line_preference(args.line_preference)
    for line in preferred:
        if network.find_line(line) is None:
            print(f"Warning: line '{line}' is not in the network; the preference has no effect on it")

    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except ValueError as exc:
        parser.error(str(exc))

    router = SubwayRouter(network)

    if args.query is not None:
        ok = execute_query(router, network, args.query, config, args.format, args.output_file)
        return 0 if ok else 1

    interactive_session(router, network, config, args.format, args.output_file)
    return 0


if __name__ == "__main__":
    sys.exit(main())
