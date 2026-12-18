"""Command line interface for the Beijing Subway fare calculator.

Usage (from the project root):
    python -m src                              # interactive queries
    python -m src --format json --mode least_transfer
    python -m src --output_file out/result.txt --max_transfers 2
    python -m src --line_preference "Line 1"
    python -m src --check_data
"""

from __future__ import annotations

import argparse
import sys
from typing import Callable, List, Optional, Sequence, Tuple

from .data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from .data_manager import check_data_integrity
from .models import SubwayNetwork, build_network
from .pathfinding import VALID_MODES, PathfindingConfig
from .query_service import QueryError, run_query
from .report import export_result, format_json, format_text

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_WORDS = ("q", "quit", "exit")


class InputFormatError(Exception):
    """Raised when a query line does not match 'Starting Station; Ending Station'."""


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command line argument parser."""
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Beijing Subway fare calculation system (CLI).",
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), comma separated, e.g. \"Line 1\"")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser


def parse_query_line(text: str) -> Tuple[str, str]:
    """Split 'Starting Station; Ending Station' into its two names.

    Raises:
        InputFormatError: If the separator is missing/duplicated or a name is empty.
    """
    if text.count(";") != 1:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    start, end = (part.strip() for part in text.split(";"))
    if not start or not end:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    return start, end


def parse_preferred_lines(value: Optional[str], known_lines: Sequence[str],
                          warn: Callable[[str], None] = print) -> List[str]:
    """Parse the --line_preference value and warn about unknown line names."""
    if not value:
        return []
    lines = [part.strip() for part in value.split(",") if part.strip()]
    for line in lines:
        if line not in known_lines:
            warn(f"Warning: line '{line}' is not present in the network data")
    return lines


def run_check(data: dict) -> int:
    """Print the integrity report. Returns 0 when there are no errors, else 1."""
    report = check_data_integrity(data)
    print("Data integrity check")
    print("-" * 40)
    for msg in report.errors:
        print(f"ERROR:   {msg}")
    for msg in report.warnings:
        print(f"WARNING: {msg}")
    if report.ok:
        print(f"OK: no errors found ({len(report.warnings)} warning(s))")
        return 0
    print(f"FAILED: {len(report.errors)} error(s) found")
    return 1


def _print_result(result: dict, fmt: str) -> None:
    print(format_text(result) if fmt == "text" else format_json(result, pretty=True))


def interactive_loop(
    network: SubwayNetwork,
    config: PathfindingConfig,
    fmt: str = "text",
    output_file: Optional[str] = None,
) -> int:
    """Run continuous queries until the user quits. Returns the exit code."""
    print("Beijing Subway fare calculator")
    print("Enter 'Starting Station; Ending Station' (type 'q' to quit).")
    while True:
        try:
            raw = input("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        raw = raw.strip()
        if not raw:
            continue
        if raw.lower() in EXIT_WORDS:
            break

        try:
            start, end = parse_query_line(raw)
        except InputFormatError as exc:
            print(f"Error: {exc}")
            continue

        try:
            result = run_query(network, start, end, config)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # path or fare calculation failure
            print(f"Error: calculation failed: {exc}")
            continue

        try:
            _print_result(result, fmt)
        except Exception as exc:
            print(f"Error: could not render result: {exc}")
            continue

        if output_file:
            try:
                path = export_result(result, fmt, output_file)
                print(f"Result appended to {path}")
            except (OSError, ValueError) as exc:
                print(f"Error: could not write output file: {exc}")
    print("Goodbye.")
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be non-negative")

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_check(data)

    try:
        network = build_network(data)
    except (ValueError, KeyError, TypeError) as exc:
        print(f"Error: subway data could not be modelled: {exc}", file=sys.stderr)
        return 1

    preferred = parse_preferred_lines(args.line_preference, network.lines())
    config = PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
    )
    return interactive_loop(network, config, args.format, args.output_file)
