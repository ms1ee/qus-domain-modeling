"""Command-line interface for the Beijing Subway fare calculation system.

Usage examples:
    python cli.py
    python cli.py --mode least_transfer --format json
    python cli.py --mode comprehensive --max_transfers 2 --line_preference "Line 1"
    python cli.py --output_file result.txt
    python cli.py --check_data
"""

import argparse
import re
import sys

import report
from data_checker import DataChecker
from data_loader import DATA_FILE_PATH, DataLoadError, build_graph, load_subway_data
from pathfinding import VALID_MODES, PathfindingConfig
from route_service import (QueryError, StationNotFoundError, resolve_station,
                           run_query)

INPUT_PROMPT = "Enter 'Starting Station; Ending Station' (or 'quit' to exit): "
SEPARATOR_PATTERN = re.compile(r"[;,，；]")
QUIT_WORDS = ("quit", "exit", "q")


class InputFormatError(Exception):
    """Raised when a query line does not follow the expected format."""


def _non_negative_int(text):
    try:
        value = int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer: {text!r}") from exc
    if value < 0:
        raise argparse.ArgumentTypeError("must be a non-negative integer")
    return value


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI).")
    parser.add_argument("--output_file", default=None,
                        help="write each query result to this file")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), comma separated, e.g. \"Line 1\"")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser.parse_args(argv)


def parse_query(text):
    """Split 'Starting Station; Ending Station' into two non-empty names."""
    parts = [p.strip() for p in SEPARATOR_PATTERN.split(text)]
    if len(parts) != 2 or not all(parts):
        raise InputFormatError(
            "Input format incorrect, please use 'Starting Station; Ending Station' format")
    return parts[0], parts[1]


def parse_line_preference(text):
    """Turn the --line_preference argument into a list of line names."""
    if not text:
        return []
    return [p.strip() for p in text.split(",") if p.strip()]


def _resolve(graph, raw, role):
    """Standardise a station name, printing a notice when it was changed."""
    try:
        name, changed = resolve_station(graph, raw)
    except StationNotFoundError as exc:
        raise StationNotFoundError(
            f"{role} station '{raw}' does not exist, please check the station name") from exc
    if changed and name != raw:
        print(f"Note: {role.lower()} station '{raw}' matched to '{name}'")
    return name


def handle_query(graph, raw_text, config, fmt):
    """Process one query line and return the rendered report text."""
    start_raw, end_raw = parse_query(raw_text)
    start = _resolve(graph, start_raw, "Starting")
    end = _resolve(graph, end_raw, "Ending")
    result = run_query(graph, start, end, config)
    return report.render(result, fmt)


def run_check_data(graph):
    """Run the integrity check and return the process exit code."""
    checker = DataChecker(graph)
    checker.run()
    print(checker.report())
    return 0 if checker.all_valid() else 1


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    args = parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
        graph = build_graph(data)
    except DataLoadError as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_check_data(graph)

    preferred = parse_line_preference(args.line_preference)
    unknown = [p for p in preferred if p not in graph.all_lines()]
    if unknown:
        print(f"Warning: unknown line(s) in --line_preference: {', '.join(unknown)}")

    try:
        config = PathfindingConfig(args.mode, args.max_transfers, preferred)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    print("Beijing Subway Fare Calculation System")
    print(f"Mode: {config.mode}, max transfers: "
          f"{'unlimited' if config.max_transfers is None else config.max_transfers}, "
          f"line preference: {', '.join(preferred) if preferred else 'none'}")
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
        if text.lower() in QUIT_WORDS:
            break

        try:
            content = handle_query(graph, text, config, args.format)
        except (InputFormatError, StationNotFoundError, QueryError) as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # unexpected failures must not end the session
            print(f"Error: unexpected failure while processing query: {exc}")
            continue

        print(content)
        if args.output_file:
            try:
                report.write_report(content, args.output_file)
                print(f"Result written to {args.output_file}")
            except OSError as exc:
                print(f"Error: could not write output file: {exc}")

    print("Goodbye.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
