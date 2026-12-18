"""Command-line interface for the Beijing Subway fare calculation system.

Users enter queries in the form ``Starting Station; Ending Station``. After
each query the program returns to the prompt for the next one. Enter
``quit`` (or send end-of-file) to exit.
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Optional

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from data_loader import DataLoadError, load_subway_data  # noqa: E402
from network import StationNotFoundError, SubwayNetwork  # noqa: E402
from pathfinding import (  # noqa: E402
    VALID_MODES,
    MODE_SHORTEST_DISTANCE,
    PathfindingConfig,
    PathNotFoundError,
)
from report import format_json, format_text  # noqa: E402
from route_query import run_query  # noqa: E402

INPUT_PROMPT = "Enter 'Starting Station; Ending Station' (or 'quit' to exit): "
FORMAT_ERROR = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_WORDS = ("quit", "exit", "q")


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (interactive CLI)."
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", dest="output_format", choices=["text", "json"],
                        default="text", help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser.parse_args(argv)


def _non_negative_int(value: str) -> int:
    """argparse type for non-negative integers."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer: {value!r}") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value must be non-negative")
    return number


def parse_query_input(text: str) -> tuple[str, str]:
    """Split 'Starting Station; Ending Station' into two stripped names.

    Raises:
        ValueError: If the input does not follow the required format.
    """
    parts = text.split(";")
    if len(parts) != 2:
        raise ValueError(FORMAT_ERROR)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise ValueError(FORMAT_ERROR)
    return start, end


def run_check_data(network: SubwayNetwork) -> int:
    """Run the integrity check, print the report, and return an exit code."""
    issues = network.check_integrity()
    print(f"Stations: {len(network.station_to_number)}, "
          f"connections: {len(network.edges)}, lines: {len(network.all_lines())}")
    if not issues:
        print("Data integrity check passed: no issues found.")
        return 0
    print(f"Data integrity check found {len(issues)} issue(s):")
    for issue in issues:
        print(f"  - {issue}")
    return 1


def write_to_file(path: str, content: str) -> bool:
    """Append query output to a file. Returns True on success."""
    try:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(content)
            handle.write("\n\n")
        return True
    except OSError as exc:
        print(f"Error: cannot write to output file '{path}': {exc}")
        return False


def handle_query(
    network: SubwayNetwork,
    text: str,
    config: PathfindingConfig,
    output_format: str,
    output_file: Optional[str],
) -> bool:
    """Process one query line. Returns True if a result was produced."""
    try:
        start_in, end_in = parse_query_input(text)
    except ValueError as exc:
        print(f"Error: {exc}")
        return False

    try:
        start = network.resolve_station(start_in)
    except StationNotFoundError:
        print(f"Starting station '{start_in}' does not exist, please check the station name")
        return False
    try:
        end = network.resolve_station(end_in)
    except StationNotFoundError:
        print(f"Ending station '{end_in}' does not exist, please check the station name")
        return False

    if start == end:
        print("Error: Starting station cannot be the same as the ending station")
        return False

    try:
        result = run_query(network, start, end, config)
    except PathNotFoundError:
        print(f"No route found from '{start}' to '{end}' under the current settings")
        return False
    except ValueError as exc:
        print(f"Path calculation error: {exc}")
        return False
    except Exception as exc:  # defensive: keep the CLI alive
        print(f"Unexpected error during path or fare calculation: {exc}")
        return False

    try:
        output = format_json(result) if output_format == "json" else format_text(result)
    except Exception as exc:
        print(f"Error while formatting the result: {exc}")
        return False

    print(output)
    if output_file:
        if write_to_file(output_file, output):
            print(f"Result saved to {output_file}")
    print()
    return True


def main(argv: Optional[list[str]] = None) -> int:
    """Entry point of the CLI. Returns a process exit code."""
    args = parse_args(argv)

    try:
        network = SubwayNetwork(load_subway_data())
    except (DataLoadError, KeyError, TypeError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_check_data(network)

    preferred = [args.line_preference] if args.line_preference else []
    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except ValueError as exc:
        print(f"Error: invalid configuration: {exc}", file=sys.stderr)
        return 2

    if preferred and not any(line in network.all_lines() for line in preferred):
        print(f"Warning: line '{args.line_preference}' is not in the dataset; "
              f"the preference has no effect.")

    print("Beijing Subway Fare Calculation System")
    print(f"Mode: {config.mode}" + (f", max transfers: {config.max_transfers}"
                                    if config.max_transfers is not None else ""))
    print("Type 'quit' to exit.")

    while True:
        try:
            line = input(INPUT_PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = line.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break
        handle_query(network, text, config, args.output_format, args.output_file)
    return 0


if __name__ == "__main__":
    sys.exit(main())
