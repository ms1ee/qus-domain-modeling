"""Command-line interface for the Beijing Subway fare calculation system.

Supports:
  * continuous interactive queries in the "Starting Station; Ending Station" format
  * command-line options: --output_file, --format, --mode, --max_transfers,
    --line_preference and --check_data
  * multi-level error handling with user-friendly messages
"""
import argparse
import os
import re
import sys

from data_loader import DATA_FILE_PATH
from pathfinding import MODES, MODE_SHORTEST_DISTANCE, PathfindingConfig
from path_report import RouteNotFoundError, plan_route, render_json, render_text
from subway_network import StationNotFoundError, SubwayNetwork

EXIT_WORDS = {"q", "quit", "exit"}
# Accept ';' as the documented separator, and ',' (ASCII or full-width) as an alternative.
QUERY_SEPARATOR = re.compile(r"[;,\uff1b\uff0c]")
FORMAT_ERROR_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


def _non_negative_int(value):
    """argparse type helper: parse a non-negative integer."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: '{value}'") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value must be a non-negative integer")
    return number


def build_parser():
    """Create the argument parser for the CLI."""
    parser = argparse.ArgumentParser(
        prog="beijing_subway_fare",
        description="Beijing Subway fare calculation system (CLI).",
    )
    parser.add_argument("--output_file", default=None,
                        help="Write query results to this file (overwritten on each query).")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="Output format: 'text' (default) or 'json'.")
    parser.add_argument("--mode", choices=list(MODES), default=MODE_SHORTEST_DISTANCE,
                        help="Path query mode (default: shortest_distance).")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="Maximum number of transfers allowed in a path.")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line(s), e.g. 'Line 1' (comma separated for several).")
    parser.add_argument("--check_data", action="store_true",
                        help="Run the data integrity check and exit.")
    return parser


def parse_query(text):
    """Split a query of the form 'Starting Station; Ending Station'.

    Returns (start_name, end_name). Raises ValueError with a user-facing
    message when the format is wrong.
    """
    parts = [part.strip() for part in QUERY_SEPARATOR.split(text)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise ValueError(FORMAT_ERROR_MESSAGE)
    return parts[0], parts[1]


def parse_line_preference(text, network):
    """Parse the --line_preference value into a list of official line names.

    Unknown lines are reported with a warning and dropped.
    """
    known = {line.lower(): line for line in network.all_lines()}
    result = []
    for raw in text.split(","):
        raw = raw.strip()
        if not raw:
            continue
        line = known.get(raw.lower())
        if line is None:
            print(f"Warning: unknown line '{raw}' in --line_preference, ignored.")
            continue
        if line not in result:
            result.append(line)
    return result


def _resolve(network, name, label):
    """Standardize a station name, reporting fuzzy matches to the user."""
    try:
        standard, exact = network.resolve_station(name)
    except StationNotFoundError as exc:
        raise ValueError(
            f"{label} station '{name}' does not exist, please check the station name"
        ) from exc
    notes = []
    if not exact:
        notes.append(f"Note: {label.lower()} station '{name}' matched to nearest station '{standard}'.")
    return standard, notes


def process_query(network, text, config, fmt):
    """Process a single query string.

    Returns (notes, output_text). Raises ValueError or RouteNotFoundError
    with user-facing messages on failure.
    """
    start_raw, end_raw = parse_query(text)
    start, notes_start = _resolve(network, start_raw, "Starting")
    end, notes_end = _resolve(network, end_raw, "Ending")
    notes = notes_start + notes_end
    if start == end:
        raise ValueError("Starting station cannot be the same as the ending station")
    route = plan_route(network, start, end, config)
    output = render_json(route) if fmt == "json" else render_text(route)
    return notes, output


def _write_output_file(path, content):
    """Write the content to the output file, reporting any I/O problem."""
    try:
        directory = os.path.dirname(os.path.abspath(path))
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
            fh.write("\n")
        print(f"Result written to {path}")
    except OSError as exc:
        print(f"Error: could not write output file '{path}': {exc}")


def main(argv=None):
    """CLI entry point. Returns a process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        network = SubwayNetwork(data_path=DATA_FILE_PATH)
    except (OSError, ValueError, KeyError) as exc:
        print(f"Error: failed to load subway data: {exc}")
        return 1

    if args.check_data:
        ok, messages = network.check_data_integrity()
        for message in messages:
            print(message)
        print("Data integrity check PASSED." if ok else "Data integrity check FAILED.")
        return 0 if ok else 1

    preferred = []
    if args.line_preference:
        preferred = parse_line_preference(args.line_preference, network)

    try:
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                                   preferred_lines=preferred)
    except ValueError as exc:
        print(f"Error: {exc}")
        return 2

    print("Beijing Subway Fare Calculation System")
    print("Enter a query as 'Starting Station; Ending Station'. Type 'q' to quit.")

    while True:
        try:
            text = input("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break

        stripped = text.strip()
        if not stripped:
            continue
        if stripped.lower() in EXIT_WORDS:
            break

        try:
            notes, output = process_query(network, stripped, config, args.format)
        except ValueError as exc:
            print(f"Error: {exc}")
            continue
        except RouteNotFoundError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # pragma: no cover - safety net for unexpected failures
            print(f"Error: unexpected failure while calculating the route: {exc}")
            continue

        for note in notes:
            print(note)
        print(output)

        if args.output_file:
            _write_output_file(args.output_file, output)

    print("Goodbye.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
