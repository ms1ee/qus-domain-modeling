"""Command-line interface for the Beijing Subway fare calculation system."""
import argparse
import json
import re
import sys

from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from fare_calculator import FareCalculationError
from network import StationNotFoundError, SubwayNetwork
from pathfinding import MODES, PathfindingConfig, PathNotFoundError, plan_route
from visualizer import json_report, text_report

INPUT_FORMAT_HINT = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_COMMANDS = ("quit", "exit", "q")
SEPARATOR_PATTERN = re.compile(r"[;\uff1b]")  # ASCII and full-width semicolons


class QueryError(ValueError):
    """Raised for user-facing query problems (format, unknown station, etc.)."""


def _non_negative_int(value):
    """argparse type helper for non-negative integers."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: '{value}'") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("must be a non-negative integer")
    return number


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI).")
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file (text: blocks; "
                             "json: one JSON object per line)")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=MODES, default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), e.g. \"Line 1\" or \"Line 1,Line 2\"")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser.parse_args(argv)


def parse_query(text):
    """Split 'Starting Station; Ending Station' into two station names.

    Raises:
        QueryError: If the format is incorrect.
    """
    parts = SEPARATOR_PATTERN.split(text)
    if len(parts) != 2:
        raise QueryError(INPUT_FORMAT_HINT)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise QueryError(INPUT_FORMAT_HINT)
    return start, end


def validate_query(network, start, end):
    """Standardize and validate both station names.

    Returns:
        tuple[str, str]: Official names of the start and end stations.

    Raises:
        QueryError: If a station does not exist or both stations are the same.
    """
    try:
        start_name, _ = network.resolve_station(start)
    except StationNotFoundError as exc:
        raise QueryError(
            f"Starting station '{start}' does not exist, please check the station name") from exc
    try:
        end_name, _ = network.resolve_station(end)
    except StationNotFoundError as exc:
        raise QueryError(
            f"Ending station '{end}' does not exist, please check the station name") from exc
    if start_name == end_name:
        raise QueryError("Starting station cannot be the same as the ending station")
    return start_name, end_name


def parse_preferences(value, network):
    """Parse and validate the --line_preference argument.

    Raises:
        QueryError: If a named line does not exist.
    """
    if not value:
        return []
    preferences = [item.strip() for item in value.split(",") if item.strip()]
    for line in preferences:
        if line not in network.line_names:
            raise QueryError(f"Unknown line in --line_preference: '{line}'")
    return preferences


def render(result, fmt):
    """Return the string representation of a route result in the given format."""
    if fmt == "json":
        return json.dumps(json_report(result), ensure_ascii=False, indent=2)
    return text_report(result)


def append_output(path, result, fmt):
    """Append a route result to the output file.

    Raises:
        QueryError: If the file cannot be written.
    """
    try:
        with open(path, "a", encoding="utf-8") as handle:
            if fmt == "json":
                handle.write(json.dumps(json_report(result), ensure_ascii=False) + "\n")
            else:
                handle.write(text_report(result) + "\n\n")
    except OSError as exc:
        raise QueryError(f"Cannot write output file '{path}': {exc}") from exc


def run_query(network, text, config, fmt, output_file):
    """Process one query line end-to-end: parse, validate, compute, display and export.

    Raises:
        QueryError: For any user-facing failure.
    """
    start, end = parse_query(text)
    start_name, end_name = validate_query(network, start, end)
    try:
        result = plan_route(network, start_name, end_name, config)
    except PathNotFoundError as exc:
        raise QueryError(f"No route found: {exc}") from exc
    except FareCalculationError as exc:
        raise QueryError(f"Fare calculation error: {exc}") from exc

    print(render(result, fmt))
    if output_file:
        append_output(output_file, result, fmt)
        print(f"Result appended to {output_file}")
    return result


def interactive_loop(network, config, fmt, output_file):
    """Run continuous query cycles until the user quits."""
    print("Beijing Subway fare calculator.")
    print("Enter 'Starting Station; Ending Station' to query, or 'quit' to exit.")
    while True:
        try:
            raw = input("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break
        try:
            run_query(network, text, config, fmt, output_file)
        except QueryError as exc:
            print(f"Error: {exc}")
        except Exception as exc:  # defensive: keep the session alive
            print(f"Error: unexpected failure while processing query: {exc}")
    print("Goodbye.")


def main(argv=None):
    """CLI entry point. Returns a process exit code."""
    args = parse_args(argv)

    try:
        network = SubwayNetwork(load_subway_data(DATA_FILE_PATH))
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        issues = network.check_integrity()
        if not issues:
            print("Data integrity check passed.")
            return 0
        print(f"Data integrity check found {len(issues)} issue(s):")
        for issue in issues:
            print(f" - {issue}")
        return 1

    try:
        preferred = parse_preferences(args.line_preference, network)
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                                   preferred_lines=preferred)
    except (QueryError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    interactive_loop(network, config, args.format, args.output_file)
    return 0
