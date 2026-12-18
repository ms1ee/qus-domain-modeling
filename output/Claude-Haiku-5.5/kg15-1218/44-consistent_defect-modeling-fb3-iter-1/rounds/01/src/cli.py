"""Command-line interface for the Beijing Subway fare calculation system.

Supports interactive continuous queries in the form
``Starting Station; Ending Station``, with validation and error handling,
plus the command-line options ``--output_file``, ``--format``, ``--mode``,
``--max_transfers``, ``--line_preference`` and ``--check_data``.
"""

import argparse
import re
import sys

from data_loader import DATA_FILE_PATH
from integrity import DataIntegrityChecker
from network import PathNotFoundError, StationNotFoundError, SubwayNetwork
from pathfinding import VALID_MODES, PathfindingConfig
from report import REPORT_FORMATS, ReportGenerator

FORMAT_ERROR_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
SEPARATOR_PATTERN = re.compile(r"[;,；，]")
EXIT_COMMANDS = ("quit", "exit", "q")


class QueryFormatError(ValueError):
    """Raised when a query line does not follow the 'Start; End' format."""


def _non_negative_int(text):
    """argparse type: a non-negative integer."""
    try:
        value = int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer: {text!r}") from exc
    if value < 0:
        raise argparse.ArgumentTypeError("must be a non-negative integer")
    return value


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation system (CLI).",
    )
    parser.add_argument("--output_file", default=None,
                        help="write the latest query result to this file")
    parser.add_argument("--format", choices=REPORT_FORMATS, default="text",
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), e.g. 'Line 1' (comma-separated for several)")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def parse_query(text):
    """Split a query into ``(starting_station, ending_station)``.

    Accepts ';' as the documented separator (',' and full-width variants also work).

    Raises:
        QueryFormatError: If the text does not contain exactly two non-empty parts.
    """
    parts = [part.strip() for part in SEPARATOR_PATTERN.split(text)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise QueryFormatError(FORMAT_ERROR_MESSAGE)
    return parts[0], parts[1]


def parse_line_preference(text):
    """Convert the --line_preference argument into a list of line names."""
    if not text:
        return []
    return [part.strip() for part in text.split(",") if part.strip()]


def execute_query(network, raw, config, reporter):
    """Validate, plan and report one query.

    Returns:
        bool: True if a route was produced and reported successfully.
    """
    try:
        start_raw, end_raw = parse_query(raw)
    except QueryFormatError as exc:
        print(f"Error: {exc}")
        return False

    try:
        start, start_exact = network.resolve_station(start_raw)
    except StationNotFoundError:
        print(f"Error: Starting station '{start_raw}' does not exist, please check the station name")
        return False
    try:
        end, end_exact = network.resolve_station(end_raw)
    except StationNotFoundError:
        print(f"Error: Ending station '{end_raw}' does not exist, please check the station name")
        return False

    if not start_exact:
        print(f"Note: starting station '{start_raw}' matched to nearest station '{start}'.")
    if not end_exact:
        print(f"Note: ending station '{end_raw}' matched to nearest station '{end}'.")

    if start == end:
        print("Error: Starting station cannot be the same as the ending station")
        return False

    try:
        route = network.plan_route(start, end, config)
    except PathNotFoundError as exc:
        print(f"Error: {exc}")
        return False
    except ValueError as exc:
        print(f"Error: {exc}")
        return False
    except RuntimeError as exc:
        print(f"Error: {exc}")
        return False
    except Exception as exc:  # defensive: path calculation must not crash the CLI
        print(f"Error: path calculation failed: {exc}")
        return False

    try:
        content = reporter.generate(route)
    except Exception as exc:
        print(f"Error: report generation failed: {exc}")
        return False

    print(content)
    if reporter.output_file:
        try:
            path = reporter.save(content)
            print(f"Result written to {path}")
        except (OSError, ValueError) as exc:
            print(f"Error: could not write output file: {exc}")
    return True


def main(argv=None):
    """Run the CLI. Returns the process exit code."""
    args = build_arg_parser().parse_args(argv)

    try:
        network = SubwayNetwork(data_path=DATA_FILE_PATH)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Error: failed to load subway data from '{DATA_FILE_PATH}': {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        checker = DataIntegrityChecker(network)
        passed = checker.run()
        print(checker.format_report())
        return 0 if passed else 1

    preferred = parse_line_preference(args.line_preference)
    known_lines = set(network.line_names())
    for line in preferred:
        if line not in known_lines:
            print(f"Warning: line preference '{line}' is not a known line.")

    try:
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                                   preferred_lines=preferred)
        reporter = ReportGenerator(output_format=args.format, output_file=args.output_file)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    print("Beijing Subway Fare Calculation System")
    print("Enter a query as 'Starting Station; Ending Station'. Type 'quit' to exit.")

    while True:
        try:
            raw = input("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        raw = raw.strip()
        if not raw:
            continue
        if raw.lower() in EXIT_COMMANDS:
            break
        execute_query(network, raw, config, reporter)

    print("Goodbye.")
    return 0
