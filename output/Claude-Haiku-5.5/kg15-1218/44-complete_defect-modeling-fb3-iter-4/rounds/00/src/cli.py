"""Command-line interface for the Beijing Subway fare calculator.

Supports an interactive, continuous query loop with input validation and
error handling, command-line options for output format, output file,
query mode, transfer limit, line preference and data integrity checking.
"""

import argparse
import sys

from data_loader import DataLoadError
from network import SubwayNetwork
from pathfinding import PathfindingConfig, ShortestPath
from reporting import build_route, format_json, format_text, write_report

PROMPT = "Enter query ('Starting Station; Ending Station', or 'q' to quit): "
FORMAT_ERROR_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_COMMANDS = ("q", "quit", "exit")
SEPARATOR = ";"


class QueryError(Exception):
    """A user-facing error raised while handling a query."""


def _non_negative_int(text):
    """argparse type helper for non-negative integers."""
    try:
        value = int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: '{text}'") from exc
    if value < 0:
        raise argparse.ArgumentTypeError("--max_transfers must be >= 0")
    return value


def parse_arguments(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI)."
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=PathfindingConfig.MODES, default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="comma-separated preferred line names, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser.parse_args(argv)


def parse_query_input(raw_input):
    """Split 'Starting Station; Ending Station' into two raw names.

    Raises:
        QueryError: If the input does not contain exactly one separator or
            either side is empty.
    """
    if raw_input.count(SEPARATOR) != 1:
        raise QueryError(FORMAT_ERROR_MESSAGE)
    start_raw, end_raw = (part.strip() for part in raw_input.split(SEPARATOR))
    if not start_raw or not end_raw:
        raise QueryError(FORMAT_ERROR_MESSAGE)
    return start_raw, end_raw


def resolve_station(network, raw_name, role):
    """Standardise a station name, raising a QueryError if it does not exist."""
    official = network.standardize_station_name(raw_name)
    if official is None:
        raise QueryError(f"{role} station '{raw_name}' does not exist, please check the station name")
    return official


def parse_line_preference(network, raw):
    """Parse a comma-separated list of preferred lines into official names."""
    if not raw:
        return []
    result = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        official = network.standardize_line_name(part)
        if official is None:
            available = ", ".join(network.line_names())
            raise QueryError(f"line preference '{part}' does not exist; available lines: {available}")
        if official not in result:
            result.append(official)
    return result


def run_query(network, start_name, end_name, config):
    """Compute the route between two official station names.

    Returns:
        Route: The computed route.

    Raises:
        QueryError: If no path exists or path/fare calculation fails.
    """
    start_number = network.get_station_number(start_name)
    end_number = network.get_station_number(end_name)
    if start_number is None or end_number is None:
        raise QueryError("station lookup failed, please check the station names")

    try:
        shortest = ShortestPath(network.graph, start_number, config)
        if not shortest.has_path(end_number):
            raise QueryError(
                f"no route found from '{start_name}' to '{end_name}' under the current settings "
                "(check --max_transfers and --line_preference)"
            )
        stations, edges = shortest.path_with_edges(end_number)
        transfers = shortest.get_transfer_count(end_number)
    except QueryError:
        raise
    except (ValueError, KeyError, IndexError) as exc:
        raise QueryError(f"path calculation failed: {exc}") from exc

    try:
        return build_route(network, stations, edges, transfers)
    except (ValueError, TypeError, ArithmeticError) as exc:
        raise QueryError(f"fare calculation failed: {exc}") from exc


def answer_query(network, raw_input, config, output_format):
    """Validate a raw query string and render its result.

    Returns:
        str: The rendered report in the requested format.

    Raises:
        QueryError: On any validation or calculation error.
    """
    start_raw, end_raw = parse_query_input(raw_input)
    start = resolve_station(network, start_raw, "Starting")
    end = resolve_station(network, end_raw, "Ending")
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")

    route = run_query(network, start, end, config)
    if output_format == "json":
        return format_json(route, start, end, config.mode, config.max_transfers, config.preferred_lines)
    return format_text(route, start, end, config.mode)


def run_data_check(network):
    """Print the data integrity report and return an exit code."""
    report = network.check_integrity()
    if report.passed:
        print("Data integrity check: PASSED")
        return 0
    print("Data integrity check: FAILED")
    for issue in report.issues:
        print(f"  - {issue}")
    return 1


def run_interactive(network, config, output_format, output_file):
    """Run the continuous query loop until the user quits."""
    print("Beijing Subway fare calculator. Type 'q' to quit.")
    while True:
        try:
            raw = input(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        raw = raw.strip()
        if not raw:
            continue
        if raw.lower() in EXIT_COMMANDS:
            break
        try:
            content = answer_query(network, raw, config, output_format)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # last-resort guard keeps the session alive
            print(f"Error: unexpected failure while answering query: {exc}")
            continue

        print(content)
        if output_file:
            try:
                write_report(content, output_file)
                print(f"Result appended to {output_file}")
            except OSError as exc:
                print(f"Error: could not write output file '{output_file}': {exc}")
    print("Goodbye.")
    return 0


def main(argv=None):
    """CLI entry point. Returns the process exit code."""
    args = parse_arguments(argv)

    try:
        network = SubwayNetwork()
    except (DataLoadError, KeyError, TypeError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_data_check(network)

    try:
        preferred = parse_line_preference(network, args.line_preference)
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except (QueryError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    try:
        return run_interactive(network, config, args.format, args.output_file)
    except KeyboardInterrupt:
        print()
        return 130
