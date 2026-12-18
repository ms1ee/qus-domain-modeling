"""Command-line interface of the Beijing Subway fare calculation system."""

import argparse
import re
import sys

try:
    from .data_loader import DATA_FILE_PATH, load_subway_data
    from .data_manager import SubwayNetwork
    from .path_report import build_route_info, format_json, format_text
    from .pathfinding import (
        MODE_COMPREHENSIVE,
        MODE_LEAST_TRANSFER,
        MODE_SHORTEST_DISTANCE,
        PathfindingConfig,
        ShortestPath,
    )
except ImportError:  # imported as a top-level module (src/ on sys.path)
    from data_loader import DATA_FILE_PATH, load_subway_data
    from data_manager import SubwayNetwork
    from path_report import build_route_info, format_json, format_text
    from pathfinding import (
        MODE_COMPREHENSIVE,
        MODE_LEAST_TRANSFER,
        MODE_SHORTEST_DISTANCE,
        PathfindingConfig,
        ShortestPath,
    )

EXIT_WORDS = {"quit", "exit", "q"}
# Accepts ';' or ',' (plus full-width variants) as the separator.
SEPARATOR_PATTERN = re.compile(r"[;,\uff1b\uff0c]")


class QueryError(Exception):
    """Base class for user-facing query errors."""


class InputFormatError(QueryError):
    """Raised when the query text does not follow the expected format."""


class StationNotFoundError(QueryError):
    """Raised when a station name cannot be resolved."""


def parse_query(text):
    """Split a query into starting and ending station names.

    Raises:
        InputFormatError: If the text is not of the form 'Start; End'.
    """
    parts = [part.strip() for part in SEPARATOR_PATTERN.split(text)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise InputFormatError(
            "Input format incorrect, please use 'Starting Station; Ending Station' format"
        )
    return parts[0], parts[1]


def resolve_station(network, raw, role):
    """Resolve a raw station name to an official name.

    Returns:
        tuple: ``(official_name, notice)`` where notice is None for exact matches.

    Raises:
        StationNotFoundError: If no station matches.
    """
    match = network.find_station(raw)
    if match is None:
        raise StationNotFoundError(
            f"{role} station '{raw}' does not exist, please check the station name"
        )
    name, exact = match
    notice = None
    if not exact:
        notice = f"Note: {role.lower()} station '{raw}' matched to nearest station '{name}'."
    return name, notice


def parse_preferred_lines(text):
    """Turn a comma-separated line preference string into a list."""
    if not text:
        return []
    return [part.strip() for part in text.split(",") if part.strip()]


def run_query(network, text, mode, max_transfers, preferred_lines, fmt):
    """Execute one query and return ``(notices, rendered_output)``.

    Raises:
        QueryError: For any user-facing error (format, station, logic, no route).
    """
    raw_start, raw_end = parse_query(text)
    start, start_notice = resolve_station(network, raw_start, "Starting")
    end, end_notice = resolve_station(network, raw_end, "Ending")
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")

    try:
        config = PathfindingConfig(mode, max_transfers, preferred_lines)
        sp = ShortestPath(network.graph, network.number_of(start), config)
    except ValueError as exc:
        raise QueryError(f"Path calculation failed: {exc}") from exc
    except Exception as exc:  # defensive: unexpected algorithm failure
        raise QueryError(f"Path calculation exception: {exc}") from exc

    target = network.number_of(end)
    if not sp.has_path_to(target):
        raise QueryError(
            f"No route found from '{start}' to '{end}' under the current constraints"
        )
    stations, edges = sp.path_with_edges(target)

    try:
        info = build_route_info(network, start, end, mode, stations, edges)
    except Exception as exc:
        raise QueryError(f"Fare calculation exception: {exc}") from exc

    notices = [note for note in (start_notice, end_notice) if note]
    rendered = format_json(info) if fmt == "json" else format_text(info)
    return notices, rendered


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI)."
    )
    parser.add_argument("--output_file", default=None,
                        help="Append query results to this file.")
    parser.add_argument("--format", dest="fmt", choices=["text", "json"], default="text",
                        help="Output format (default: text).")
    parser.add_argument("--mode", choices=[MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER,
                                           MODE_COMPREHENSIVE],
                        default=MODE_SHORTEST_DISTANCE,
                        help="Path query mode (default: shortest_distance).")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of allowed transfers.")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line(s), comma-separated, e.g. 'Line 1'.")
    parser.add_argument("--check_data", action="store_true",
                        help="Run the data integrity check and exit.")
    return parser


def _write_output(path, content):
    """Append rendered output to a file, reporting failures without crashing."""
    try:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(content + "\n")
    except OSError as exc:
        print(f"Warning: could not write to output file '{path}': {exc}")


def interactive_loop(network, args, preferred):
    """Run continuous query cycles until the user quits or input ends."""
    print("Beijing Subway Fare Calculator")
    print("Enter 'Starting Station; Ending Station' (or 'quit' to exit).")
    while True:
        try:
            raw = input("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break

        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break

        try:
            notices, rendered = run_query(
                network, text, args.mode, args.max_transfers, preferred, args.fmt
            )
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive catch-all keeps the loop alive
            print(f"Unexpected error while processing query: {exc}")
            continue

        for note in notices:
            print(note)
        print(rendered)
        if args.output_file:
            _write_output(args.output_file, rendered)
    print("Goodbye.")


def run_check_data(network):
    """Run data integrity checks and print the result.

    Returns:
        int: 0 if no issues were found, 1 otherwise.
    """
    issues = network.check_integrity()
    if not issues:
        print("Data integrity check passed.")
        return 0
    print(f"Data integrity check found {len(issues)} issue(s):")
    for issue in issues:
        print(f"  - {issue}")
    return 1


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
        network = SubwayNetwork(data)
    except (OSError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}")
        return 1

    if args.check_data:
        return run_check_data(network)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    preferred = parse_preferred_lines(args.line_preference)
    interactive_loop(network, args, preferred)
    return 0
