"""
Command-line interface for the Beijing Subway fare calculation system.

Supports interactive continuous queries in the form
"Starting Station; Ending Station", validation of input, command-line
options for output format, output file export, path mode, transfer limit,
line preference and data integrity checks.
"""

import argparse
import difflib
import json
import sys

from data_loader import load_subway_data, DATA_FILE_PATH
from data_manager import DataManager
from fare_calculator import Sum_money  # noqa: F401  (imported to surface fare module errors early)
from network import build_network
from pathfinding import (
    MODE_SHORTEST_DISTANCE,
    VALID_MODES,
    PathfindingConfig,
    ShortestPath,
)
from visualizer import build_report, format_json, format_text

EXIT_COMMANDS = ("q", "quit", "exit")


class QueryError(Exception):
    """Base class for user-facing query errors."""


class InputFormatError(QueryError):
    """Raised when the query text does not follow the expected format."""


class StationNotFoundError(QueryError):
    """Raised when a station name is not part of the network."""


class LogicalQueryError(QueryError):
    """Raised for logically invalid queries (e.g. identical stations)."""


class PathCalculationError(QueryError):
    """Raised when the path computation fails unexpectedly."""


class PathNotFoundError(QueryError):
    """Raised when no route satisfies the constraints."""


class FareCalculationError(QueryError):
    """Raised when fare or report computation fails."""


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation and route query system."
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), e.g. 'Line 1' (comma-separated for several)")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser.parse_args(argv)


def build_config(args):
    """Create a PathfindingConfig from parsed arguments.

    Raises:
        ValueError: if the configuration is invalid.
    """
    preferred = []
    if args.line_preference:
        preferred = [item.strip() for item in args.line_preference.split(",") if item.strip()]
    return PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
    )


def _normalize(name):
    return "".join(name.split()).casefold()


def parse_query(text):
    """Split a query of the form 'Starting Station; Ending Station'.

    Returns:
        tuple[str, str]: the raw starting and ending station names.

    Raises:
        InputFormatError: if the format is wrong.
    """
    parts = text.split(";")
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise InputFormatError(
            "Input format incorrect, please use 'Starting Station; Ending Station' format"
        )
    return parts[0].strip(), parts[1].strip()


def standardize_station(raw_name, network, role):
    """Map a user-supplied station name onto the official station name.

    Args:
        raw_name: name typed by the user.
        network: SubwayNetwork providing the official names.
        role: "Starting" or "Ending" (used in messages).

    Raises:
        StationNotFoundError: if the station cannot be identified.
    """
    name = raw_name.strip()
    if name in network.station_to_number:
        return name
    matches = [station for station in network.station_names()
               if _normalize(station) == _normalize(name)]
    if len(matches) == 1:
        return matches[0]
    message = f"{role} station '{name}' does not exist, please check the station name"
    suggestions = difflib.get_close_matches(name, network.station_names(), n=3, cutoff=0.6)
    if suggestions:
        message += f" (did you mean: {', '.join(suggestions)}?)"
    raise StationNotFoundError(message)


def process_query(network, config, text):
    """Validate a query string and compute its report.

    Args:
        network: SubwayNetwork to query.
        config: PathfindingConfig for the search.
        text: raw query text, 'Starting Station; Ending Station'.

    Returns:
        dict: the report produced by ``visualizer.build_report``.

    Raises:
        QueryError: subclasses describe the failure category.
    """
    raw_start, raw_end = parse_query(text)
    start = standardize_station(raw_start, network, "Starting")
    end = standardize_station(raw_end, network, "Ending")
    if start == end:
        raise LogicalQueryError("Starting station cannot be the same as the ending station")

    try:
        path = ShortestPath(network.graph, network.number(start), config)
        target = network.number(end)
        if not path.has_path_to(target):
            raise PathNotFoundError(
                f"no route found from '{start}' to '{end}' under the current constraints"
            )
        stations, edges = path.path_with_edges(target)
        transfer_count = path.get_transfer_count(target)
    except QueryError:
        raise
    except Exception as exc:
        raise PathCalculationError(f"path calculation failed: {exc}") from exc

    try:
        return build_report(network, start, end, config, stations, edges, transfer_count)
    except Exception as exc:
        raise FareCalculationError(f"fare calculation failed: {exc}") from exc


def render_report(report, fmt):
    """Render a report for console output."""
    if fmt == "json":
        return format_json(report)
    return format_text(report)


def export_report(report, output_file, fmt):
    """Append a report to ``output_file``.

    Text reports are appended as blocks; JSON reports are appended as one
    compact JSON object per line (JSON Lines).

    Raises:
        OSError: if the file cannot be written.
    """
    with open(output_file, "a", encoding="utf-8") as handle:
        if fmt == "json":
            handle.write(json.dumps(report, ensure_ascii=False) + "\n")
        else:
            handle.write(format_text(report) + "\n\n")


def run_interactive(network, config, fmt, output_file, input_func=input, out=None):
    """Run the continuous query loop until the user quits.

    Returns:
        int: process exit code (0 on normal exit).
    """
    out = out or sys.stdout
    print("Enter a query as 'Starting Station; Ending Station'. Type 'q' to quit.", file=out)
    while True:
        try:
            text = input_func("Query> ")
        except (EOFError, KeyboardInterrupt):
            print(file=out)
            break
        text = text.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break
        try:
            report = process_query(network, config, text)
            rendered = render_report(report, fmt)
        except QueryError as exc:
            print(f"Error: {exc}", file=out)
            continue
        except Exception as exc:  # last-resort guard to keep the loop alive
            print(f"Unexpected error while processing query: {exc}", file=out)
            continue

        print(rendered, file=out)
        print(file=out)
        if output_file:
            try:
                export_report(report, output_file, fmt)
            except OSError as exc:
                print(f"Error: could not write to output file '{output_file}': {exc}", file=out)
    return 0


def run_data_check(data, out=None):
    """Run integrity checks on the dataset and print the results.

    Returns:
        int: 0 if no errors were found, 1 otherwise.
    """
    out = out or sys.stdout
    manager = DataManager(data)
    issues = manager.check_integrity()
    print("Data integrity check report", file=out)
    print("-" * 40, file=out)
    if not issues:
        print("No issues found.", file=out)
    for level, message in issues:
        print(f"[{level}] {message}", file=out)
    errors = sum(1 for level, _ in issues if level == "ERROR")
    warnings = len(issues) - errors
    print("-" * 40, file=out)
    print(f"Summary: {errors} error(s), {warnings} warning(s)", file=out)
    return 1 if errors else 0


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    args = parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except (OSError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_data_check(data)

    try:
        config = build_config(args)
    except ValueError as exc:
        print(f"Error: invalid option: {exc}", file=sys.stderr)
        return 2

    network = build_network(data)

    known_lines = network.all_lines()
    for line in config.preferred_lines:
        if line not in known_lines:
            print(f"Warning: preferred line '{line}' is not a known line.")

    print("Beijing Subway Fare Calculation System")
    print(f"Mode: {config.mode}")
    return run_interactive(network, config, args.format, args.output_file)
