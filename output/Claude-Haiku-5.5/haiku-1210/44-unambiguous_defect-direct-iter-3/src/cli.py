"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import sys
from dataclasses import dataclass, field
from typing import List, Optional

from data_checker import run_data_check
from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from fare_calculator import FareError
from network import SubwayNetwork
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES
from report import export_report, render_for_file, render_report
from route_planner import PathSummary, RouteError, plan_route

SEPARATORS = (";", "；", ",", "，")
EXIT_WORDS = ("quit", "exit", "q")
PROMPT = "Enter 'Starting Station; Ending Station' (or 'quit' to exit): "
FORMAT_ERROR = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class QueryInputError(Exception):
    """Raised for malformed or invalid user queries."""


@dataclass
class QueryOptions:
    """Settings shared by all queries of one CLI session."""

    mode: str = MODE_SHORTEST_DISTANCE
    max_transfers: Optional[int] = None
    preferred_lines: List[str] = field(default_factory=list)
    output_format: str = "text"
    output_file: Optional[str] = None


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (interactive CLI)."
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", dest="output_format", choices=("text", "json"),
                        default="text", help="output format (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line, e.g. 'Line 1' (comma separated for several)")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity checks and exit")
    return parser.parse_args(argv)


def split_query(text):
    """Split 'Starting Station; Ending Station' into two raw station names."""
    text = text.strip()
    positions = [index for index, ch in enumerate(text) if ch in SEPARATORS]
    if len(positions) != 1:
        raise QueryInputError(FORMAT_ERROR)
    index = positions[0]
    start = text[:index].strip()
    end = text[index + 1:].strip()
    if not start or not end:
        raise QueryInputError(FORMAT_ERROR)
    return start, end


def validate_stations(network, start_raw, end_raw):
    """Standardise and validate the station names of a query."""
    start = network.standardize_station_name(start_raw)
    if start is None:
        raise QueryInputError(
            f"Starting station '{start_raw}' does not exist, please check the station name"
        )
    end = network.standardize_station_name(end_raw)
    if end is None:
        raise QueryInputError(
            f"Ending station '{end_raw}' does not exist, please check the station name"
        )
    if start == end:
        raise QueryInputError("Starting station cannot be the same as the ending station")
    return start, end


def answer_query(network, text, options) -> PathSummary:
    """Parse, validate and answer one query string.

    Raises:
        QueryInputError, RouteError, FareError: On the respective failures.
    """
    start_raw, end_raw = split_query(text)
    start, end = validate_stations(network, start_raw, end_raw)
    return plan_route(
        network, start, end,
        mode=options.mode,
        max_transfers=options.max_transfers,
        preferred_lines=options.preferred_lines,
    )


def process_query(network, text, options):
    """Answer one query, print the result and optionally export it.

    Returns:
        The ``PathSummary`` on success, otherwise None.
    """
    try:
        summary = answer_query(network, text, options)
    except QueryInputError as exc:
        print(f"Input error: {exc}")
        return None
    except RouteError as exc:
        print(f"Path calculation error: {exc}")
        return None
    except FareError as exc:
        print(f"Fare calculation error: {exc}")
        return None
    except Exception as exc:  # safety net so the session keeps running
        print(f"Unexpected error while answering query: {exc}")
        return None

    print(render_report(summary, options.output_format))
    if options.output_file:
        try:
            export_report(render_for_file(summary, options.output_format),
                          options.output_file, append=True)
            print(f"Result appended to {options.output_file}")
        except OSError as exc:
            print(f"Could not write output file: {exc}")
    return summary


def run_session(network, options, input_func=input):
    """Run the continuous interactive query loop until the user quits."""
    while True:
        try:
            text = input_func(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        stripped = text.strip()
        if not stripped:
            continue
        if stripped.lower() in EXIT_WORDS:
            break
        process_query(network, stripped, options)


def main(argv=None) -> int:
    """Program entry point. Returns the process exit code."""
    args = parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    try:
        network = SubwayNetwork(data)
    except (KeyError, TypeError, ValueError) as exc:
        print(f"Error: cannot build subway network: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = run_data_check(network)
        print(report.to_text())
        return 0 if report.is_ok() else 1

    if args.max_transfers is not None and args.max_transfers < 0:
        print("Error: --max_transfers cannot be negative", file=sys.stderr)
        return 2

    preferred = []
    if args.line_preference:
        for raw in args.line_preference.split(","):
            raw = raw.strip()
            if not raw:
                continue
            line = network.standardize_line_name(raw)
            if line is None:
                print(f"Error: line '{raw}' does not exist in the network", file=sys.stderr)
                return 2
            if line not in preferred:
                preferred.append(line)

    options = QueryOptions(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
        output_format=args.output_format,
        output_file=args.output_file,
    )
    print("Beijing Subway Fare Calculation System")
    print("Type a query as 'Starting Station; Ending Station'. Type 'quit' to exit.")
    run_session(network, options)
    return 0
