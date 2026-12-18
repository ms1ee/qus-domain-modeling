"""Command-line entry point for the Beijing Subway fare calculation system.

Examples:
    python src/main.py
    python src/main.py --mode least_transfer --format json
    python src/main.py --output_file out/result.json --format json
    python src/main.py --check_data
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import List, Optional, Tuple

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from data_loader import DATA_FILE_PATH, load_subway_data  # noqa: E402
from data_management import check_data_integrity  # noqa: E402
from models import Query, SubwayNetwork  # noqa: E402
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathNotFoundError  # noqa: E402
from report import FORMAT_TEXT, SUPPORTED_FORMATS, render_report, write_report  # noqa: E402
from route_service import RouteService  # noqa: E402

QUIT_WORDS = ("quit", "exit", "q")
QUERY_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class InputFormatError(ValueError):
    """Raised when a query line does not follow the 'Start; End' format."""


def parse_query_text(text: str) -> Tuple[str, str]:
    """Split a 'Starting Station; Ending Station' input line.

    Raises:
        InputFormatError: If the separator is missing/duplicated or a name is empty.
    """
    parts = text.split(";")
    if len(parts) != 2:
        raise InputFormatError(QUERY_FORMAT_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(QUERY_FORMAT_MESSAGE)
    return start, end


def non_negative_int(value: str) -> int:
    """argparse type helper for non-negative integers."""
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid integer value: '{value}'") from None
    if number < 0:
        raise argparse.ArgumentTypeError("value must be a non-negative integer")
    return number


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI)."
    )
    parser.add_argument("--output_file", type=str, default=None,
                        help="Write the most recent query result to this file.")
    parser.add_argument("--format", dest="format", choices=list(SUPPORTED_FORMATS), default=FORMAT_TEXT,
                        help="Output format: text or json (default: text).")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_SHORTEST_DISTANCE,
                        help="Path query mode (default: shortest_distance).")
    parser.add_argument("--max_transfers", type=non_negative_int, default=None,
                        help="Maximum number of allowed transfers.")
    parser.add_argument("--line_preference", type=str, default=None,
                        help="Preferred line name, e.g. 'Line 1'.")
    parser.add_argument("--check_data", action="store_true",
                        help="Run the data integrity check and exit.")
    return parser


def run_query(service: RouteService, network: SubwayNetwork, args: argparse.Namespace,
              start_raw: str, end_raw: str) -> Optional[str]:
    """Validate a query, compute the route and render the report.

    Returns:
        The rendered report, or None if an error message was already printed.
    """
    start = network.resolve_name(start_raw)
    if start is None:
        print(f"Starting station '{start_raw}' does not exist, please check the station name")
        return None
    end = network.resolve_name(end_raw)
    if end is None:
        print(f"Ending station '{end_raw}' does not exist, please check the station name")
        return None
    if start == end:
        print("Starting station cannot be the same as the ending station")
        return None

    query = Query(
        start_station=start,
        end_station=end,
        mode=args.mode,
        max_transfers=args.max_transfers,
        line_preference=args.line_preference,
    )
    try:
        route = service.plan(query)
    except PathNotFoundError as exc:
        print(f"Path calculation error: {exc}")
        return None
    except ValueError as exc:
        print(f"Error: {exc}")
        return None

    try:
        return render_report(query, route, args.format)
    except ValueError as exc:
        print(f"Fare/report error: {exc}")
        return None


def run_interactive(network: SubwayNetwork, args: argparse.Namespace) -> int:
    """Run the continuous query loop until the user quits."""
    service = RouteService(network)
    print("Beijing Subway Fare Calculation System")
    print("Enter 'Starting Station; Ending Station' to query, or 'quit' to exit.")
    while True:
        try:
            raw = input("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in QUIT_WORDS:
            break
        try:
            start_raw, end_raw = parse_query_text(text)
        except InputFormatError as exc:
            print(exc)
            continue

        try:
            content = run_query(service, network, args, start_raw, end_raw)
        except Exception as exc:  # last-resort guard so the session keeps running
            print(f"Unexpected error while processing query: {exc}")
            continue
        if content is None:
            continue

        print(content)
        if args.output_file:
            try:
                saved = write_report(content, args.output_file)
                print(f"Result written to {saved}")
            except OSError as exc:
                print(f"Failed to write output file: {exc}")
    print("Goodbye.")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except (OSError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        integrity = check_data_integrity(data)
        print(integrity.to_text())
        return 0 if integrity.is_valid else 1

    network = SubwayNetwork.from_data(data)
    if args.line_preference and args.line_preference not in network.lines:
        parser.error(
            f"unknown line '{args.line_preference}'. Available lines: {', '.join(network.line_names())}"
        )
    return run_interactive(network, args)


if __name__ == "__main__":
    sys.exit(main())
