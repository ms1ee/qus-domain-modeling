"""Command-line interface: argument parsing, interactive query loop and output."""

import argparse
import sys
from typing import List, Optional, Tuple

from data_integrity import DataIntegrityChecker
from data_loader import DATA_FILE_PATH, load_subway_data
from network import SubwayNetwork
from path_report import render_json, render_text
from pathfinding import MODES, PathfindingConfig
from query_service import PathNotFoundError, QueryResult, run_query

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
QUIT_COMMANDS = ("quit", "exit", "q")


class QueryInputError(Exception):
    """Raised for malformed or invalid user input."""


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare and route calculator.")
    parser.add_argument("--output_file", default=None,
                        help="write each query result to this file instead of the console")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(MODES), default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser.parse_args(argv)


def parse_query(text: str) -> Tuple[str, str]:
    """Split 'Starting Station; Ending Station' into its two parts."""
    parts = text.replace("\uff1b", ";").split(";")
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise QueryInputError(INPUT_FORMAT_MESSAGE)
    return parts[0].strip(), parts[1].strip()


def validate_stations(network: SubwayNetwork, start_raw: str, end_raw: str) -> Tuple[str, str]:
    """Standardize station names, check existence and logical validity."""
    start = network.resolve_station_name(start_raw)
    if start is None:
        raise QueryInputError(
            f"Starting station '{start_raw}' does not exist, please check the station name")
    end = network.resolve_station_name(end_raw)
    if end is None:
        raise QueryInputError(
            f"Ending station '{end_raw}' does not exist, please check the station name")
    if start == end:
        raise QueryInputError("Starting station cannot be the same as the ending station")
    return start, end


def render_result(result: QueryResult, output_format: str) -> str:
    """Render a query result in the requested format."""
    if output_format == "json":
        return render_json(result)
    return render_text(result)


def process_query(network: SubwayNetwork, text: str,
                  config: PathfindingConfig, output_format: str) -> str:
    """Parse, validate, compute and render one query."""
    start_raw, end_raw = parse_query(text)
    start, end = validate_stations(network, start_raw, end_raw)
    result = run_query(network, start, end, config)
    return render_result(result, output_format)


def run(argv: Optional[List[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    args = parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
        network = SubwayNetwork.from_data(data, DATA_FILE_PATH)
    except (OSError, ValueError, KeyError) as exc:
        print(f"Failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        checker = DataIntegrityChecker()
        passed = checker.run(network)
        print(checker.report())
        return 0 if passed else 1

    if args.max_transfers is not None and args.max_transfers < 0:
        print("Error: --max_transfers must be non-negative", file=sys.stderr)
        return 2

    preferred: List[str] = []
    if args.line_preference:
        line = network.resolve_line_name(args.line_preference)
        if line is None:
            print(f"Error: line '{args.line_preference}' does not exist", file=sys.stderr)
            return 2
        preferred = [line]

    config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                               preferred_lines=preferred)

    print("Beijing Subway fare calculation system")
    print("Enter 'Starting Station; Ending Station' (or 'quit' to exit).")
    while True:
        try:
            raw = input("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in QUIT_COMMANDS:
            break

        try:
            output = process_query(network, text, config, args.format)
        except (QueryInputError, PathNotFoundError) as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # path or fare calculation failure; keep the session alive
            print(f"Error: calculation failed: {exc}")
            continue

        if args.output_file:
            try:
                with open(args.output_file, "w", encoding="utf-8") as handle:
                    handle.write(output + "\n")
                print(f"Result written to {args.output_file}")
            except OSError as exc:
                print(f"Error: cannot write output file: {exc}")
        else:
            print(output)
    return 0


if __name__ == "__main__":
    sys.exit(run())
