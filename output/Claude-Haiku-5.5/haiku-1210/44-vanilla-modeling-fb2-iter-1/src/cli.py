"""Command-line interface: argument parsing, input validation and the continuous query loop."""

import argparse
import sys

from data_manager import DataManager
from fare_calculator import Sum_money  # noqa: F401  (fare calculation is used via summarize_path)
from pathfinding import (
    MODE_SHORTEST_DISTANCE,
    VALID_MODES,
    PathfindingConfig,
    PathNotFoundError,
    compute_route,
)
from report import ReportFormatter, summarize_path

PROMPT = "Enter 'Starting Station; Ending Station' (or 'q' to quit): "
FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_WORDS = {"q", "quit", "exit"}


class QueryInputError(ValueError):
    """Raised when a user query fails validation."""


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (Dijkstra-based route planning)."
    )
    parser.add_argument("--output_file", default=None,
                        help="Append query results to this file.")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="Output format (default: text).")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_SHORTEST_DISTANCE,
                        help="Path query mode (default: shortest_distance).")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of transfers allowed.")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line name, e.g. 'Line 1'.")
    parser.add_argument("--check_data", action="store_true",
                        help="Run the data integrity check and exit.")
    return parser


def parse_query(text, manager):
    """Validate a 'Starting Station; Ending Station' input line.

    Returns:
        (start_name, end_name): official station names.

    Raises:
        QueryInputError: On format, existence or logical errors.
    """
    if text is None or not text.strip():
        raise QueryInputError(FORMAT_MESSAGE)
    normalized = text.replace("\uff1b", ";")  # accept full-width semicolon too
    if normalized.count(";") != 1:
        raise QueryInputError(FORMAT_MESSAGE)
    start_raw, end_raw = (part.strip() for part in normalized.split(";"))
    if not start_raw or not end_raw:
        raise QueryInputError(FORMAT_MESSAGE)

    start = manager.resolve_station(start_raw)
    if start is None:
        raise QueryInputError(
            f"Starting station '{start_raw}' does not exist, please check the station name"
        )
    end = manager.resolve_station(end_raw)
    if end is None:
        raise QueryInputError(
            f"Ending station '{end_raw}' does not exist, please check the station name"
        )
    if start == end:
        raise QueryInputError("Starting station cannot be the same as the ending station")
    return start, end


def _build_config(args, manager):
    """Create the PathfindingConfig from command-line arguments."""
    preferred = []
    if args.line_preference:
        requested = args.line_preference.strip()
        if requested in manager.lines():
            preferred = [requested]
        else:
            print(f"Warning: line '{requested}' does not exist; line preference ignored.",
                  file=sys.stderr)
    return PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
    )


def _export(output_file, text):
    """Append a rendered report to the output file."""
    with open(output_file, "a", encoding="utf-8") as fh:
        fh.write(text + "\n\n")


def process_query(line, manager, config, formatter, args):
    """Handle one user query end to end. Returns True on success."""
    try:
        start, end = parse_query(line, manager)
    except QueryInputError as exc:
        print(f"Error: {exc}")
        return False

    try:
        path = compute_route(
            manager.graph,
            manager.station_number(start),
            manager.station_number(end),
            config,
            manager.number_to_station,
        )
    except PathNotFoundError as exc:
        print(f"Path calculation error: {exc}")
        return False
    except (KeyError, ValueError) as exc:
        print(f"Path calculation error: {exc}")
        return False

    try:
        summary = summarize_path(path)
    except (ValueError, ArithmeticError) as exc:
        print(f"Fare calculation error: {exc}")
        return False

    query_info = {
        "start": start,
        "end": end,
        "mode": config.mode,
        "max_transfers": config.max_transfers,
        "line_preference": config.preferred_lines[0] if config.preferred_lines else None,
    }
    try:
        text = formatter.render(query_info, path, summary)
    except (KeyError, ValueError) as exc:
        print(f"Report generation error: {exc}")
        return False

    print(text)
    if args.output_file:
        try:
            _export(args.output_file, text)
            print(f"Result appended to {args.output_file}")
        except OSError as exc:
            print(f"Could not write output file: {exc}")
    return True


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        manager = DataManager()
    except (OSError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        errors, warnings = manager.check_data()
        for message in errors:
            print(f"ERROR: {message}")
        for message in warnings:
            print(f"WARNING: {message}")
        if not errors and not warnings:
            print("Data integrity check passed.")
        else:
            print(f"Data check finished: {len(errors)} error(s), {len(warnings)} warning(s).")
        return 1 if errors else 0

    try:
        config = _build_config(args, manager)
    except ValueError as exc:
        parser.error(str(exc))
        return 2

    formatter = ReportFormatter(args.format)
    print("Beijing Subway Fare Calculation System")
    print("Type 'q' to quit.")

    while True:
        try:
            line = input(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if line.strip().lower() in EXIT_WORDS:
            break
        if not line.strip():
            continue
        try:
            process_query(line, manager, config, formatter, args)
        except Exception as exc:  # keep the session alive on unexpected failures
            print(f"Unexpected error: {exc}")

    return 0
