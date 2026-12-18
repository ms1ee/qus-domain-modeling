"""Command-line interface of the Beijing Subway fare calculation system."""

import argparse
import re
import sys

from data_loader import DataLoadError
from fare_calculator import FareError
from network import StationNotFoundError, SubwayNetwork
from path_report import build_summary, export_report, format_result
from pathfinding import (
    MODE_SHORTEST_DISTANCE,
    SUPPORTED_MODES,
    PathfindingConfig,
    PathNotFoundError,
    find_route,
)

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
# Accepts ';' or ',' (ASCII and full-width) as separator between the two stations.
QUERY_SEPARATOR = re.compile(r"\s*[;\uff1b,\uff0c]\s*")
EXIT_COMMANDS = frozenset({"q", "quit", "exit"})
PROMPT = "Enter query 'Starting Station; Ending Station' (or 'q' to quit): "


class InputFormatError(ValueError):
    """Raised when a query line does not follow the required format."""


def parse_query(text):
    """Split a query line into (starting station, ending station).

    Raises:
        InputFormatError: If the line does not contain exactly two non-empty parts.
    """
    parts = [part.strip() for part in QUERY_SEPARATOR.split(text.strip())]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    return parts[0], parts[1]


def parse_line_preference(value):
    """Parse the --line_preference argument (comma separated line names)."""
    if not value:
        return []
    return [part.strip() for part in str(value).split(",") if part.strip()]


def _non_negative_int(text):
    """argparse type helper for non-negative integers."""
    try:
        number = int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: '{text}'") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value must not be negative")
    return number


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation and route planning system."
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="Export query results to this file (results are appended).",
    )
    parser.add_argument(
        "--format",
        dest="output_format",
        choices=("text", "json"),
        default="text",
        help="Output format: text or json (default: text).",
    )
    parser.add_argument(
        "--mode",
        choices=SUPPORTED_MODES,
        default=MODE_SHORTEST_DISTANCE,
        help="Path query mode (default: shortest_distance).",
    )
    parser.add_argument(
        "--max_transfers",
        type=_non_negative_int,
        default=None,
        help="Maximum number of transfers allowed.",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help="Preferred line(s), e.g. \"Line 1\" or comma separated list.",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="Run the data integrity check and exit.",
    )
    return parser


def resolve_station_name(network, raw, label):
    """Standardise a station name; raise StationNotFoundError if it is unknown."""
    canonical, exact = network.resolve_station(raw)
    if canonical is None:
        raise StationNotFoundError(
            f"{label} station '{raw}' does not exist, please check the station name"
        )
    if not exact:
        print(f"Notice: {label.lower()} station '{raw}' matched to nearest station '{canonical}'")
    return canonical


def answer_query(network, text, config, output_format):
    """Process one query line and return (route, summary, rendered report)."""
    start_raw, end_raw = parse_query(text)
    start = resolve_station_name(network, start_raw, "Starting")
    end = resolve_station_name(network, end_raw, "Ending")
    if start == end:
        raise ValueError("Starting station cannot be the same as the ending station")
    route = find_route(network, start, end, config)
    summary = build_summary(route)
    return route, summary, format_result(route, summary, output_format)


def main(argv=None):
    """Entry point of the CLI. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        network = SubwayNetwork()
    except (DataLoadError, KeyError, TypeError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = network.check_data()
        print(report.format())
        return 0 if report.is_ok else 1

    try:
        preferred = parse_line_preference(args.line_preference)
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        ).validate()
    except ValueError as exc:
        print(f"Error: invalid configuration: {exc}", file=sys.stderr)
        return 2

    known_lines = set(network.line_names())
    for line in preferred:
        if line not in known_lines:
            print(f"Warning: preferred line '{line}' is not a known subway line")

    print("Beijing Subway fare calculation system")
    while True:
        try:
            text = input(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        stripped = text.strip()
        if not stripped:
            continue
        if stripped.lower() in EXIT_COMMANDS:
            break

        try:
            _, _, content = answer_query(network, stripped, config, args.output_format)
        except InputFormatError as exc:
            print(f"Error: {exc}")
        except StationNotFoundError as exc:
            print(f"Error: {exc}")
        except PathNotFoundError as exc:
            print(f"Path error: {exc}")
        except FareError as exc:
            print(f"Fare calculation error: {exc}")
        except ValueError as exc:
            print(f"Error: {exc}")
        except Exception as exc:  # defensive: keep the interactive loop alive
            print(f"Unexpected error during calculation: {exc}")
        else:
            print(content)
            if args.output_file:
                try:
                    export_report(content + "\n", args.output_file, append=True)
                    print(f"Result saved to {args.output_file}")
                except OSError as exc:
                    print(f"Error: cannot write output file: {exc}")
    return 0
