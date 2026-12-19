"""Command-line interface for the Beijing Subway fare calculation system."""

from __future__ import annotations

import argparse
import re
import sys
from typing import List, Optional, Sequence, Tuple

from data_integrity import DataIntegrityChecker
from data_manager import DataManager
from models import RouteQuery, normalize_line
from network import SubwayNetwork
from pathfinding import MODE_COMPREHENSIVE, VALID_MODES
from query_service import QueryError, run_query
from report import format_report, write_report

INPUT_FORMAT_ERROR = (
    "Input format incorrect, please use 'Starting Station; Ending Station' format"
)
STATION_SEPARATOR = re.compile(r"[;；,，]")
LINE_SEPARATOR = re.compile(r"[,，]")
EXIT_WORDS = ("q", "quit", "exit")
HELP_WORDS = ("help", "?")
HELP_TEXT = (
    "Enter a query in the form 'Starting Station; Ending Station'.\n"
    "Commands: help (show this text), quit / q / exit (leave the program)."
)


def parse_query_text(text: str) -> Tuple[str, str]:
    """Split user input into starting and ending station names.

    Raises:
        ValueError: If the input does not contain exactly two non-empty parts.
    """
    parts = STATION_SEPARATOR.split(text)
    if len(parts) != 2:
        raise ValueError(INPUT_FORMAT_ERROR)
    start, end = (part.strip() for part in parts)
    if not start or not end:
        raise ValueError(INPUT_FORMAT_ERROR)
    return start, end


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculator using Dijkstra's shortest path.",
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="write the result of each query to this file (overwritten per query)",
    )
    parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="output format: text or json (default: text)",
    )
    parser.add_argument(
        "--mode",
        choices=list(VALID_MODES),
        default=MODE_COMPREHENSIVE,
        help="path query mode (default: comprehensive)",
    )
    parser.add_argument(
        "--max_transfers",
        type=int,
        default=None,
        help="maximum number of transfers allowed",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help="comma-separated preferred lines, e.g. 'Line 1,Line 2'",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="run data integrity checks and exit",
    )
    return parser


def resolve_line_preferences(network: SubwayNetwork, text: Optional[str]) -> List[str]:
    """Parse and validate the ``--line_preference`` value into canonical line names."""
    if not text:
        return []
    known = {normalize_line(line) for line in network.all_lines()}
    result: List[str] = []
    for part in LINE_SEPARATOR.split(text):
        part = part.strip()
        if not part:
            continue
        canonical = normalize_line(part)
        if canonical not in known:
            print(f"Warning: unknown line '{part}' in --line_preference was ignored", file=sys.stderr)
        elif canonical not in result:
            result.append(canonical)
    return result


def run_data_check(network: SubwayNetwork) -> int:
    """Run integrity checks, print the results and return a process exit code."""
    report = DataIntegrityChecker(network).run()
    print("Data integrity check")
    print("-" * 60)
    for message in report.messages:
        print(message)
    print("-" * 60)
    print(f"Coverage     : {'PASS' if report.coverage_passed else 'FAIL'}")
    print(f"Connectivity : {'PASS' if report.connectivity_passed else 'FAIL'}")
    print(f"Distance     : {'PASS' if report.distance_passed else 'FAIL'}")
    print(f"Overall      : {'PASS' if report.all_passed else 'FAIL'}")
    return 0 if report.all_passed else 1


def handle_query(
    network: SubwayNetwork,
    text: str,
    mode: str,
    max_transfers: Optional[int],
    preferences: List[str],
    fmt: str,
    output_file: Optional[str],
) -> Optional[str]:
    """Process one query line. Returns an error message, or None on success.

    The formatted report is printed and optionally written to ``output_file``.
    """
    try:
        start, end = parse_query_text(text)
    except ValueError as exc:
        return str(exc)

    query = RouteQuery(
        start_station=start,
        end_station=end,
        mode=mode,
        max_transfers=max_transfers,
        line_preference=list(preferences),
    )
    try:
        path = run_query(network, query)
    except QueryError as exc:
        return str(exc)
    except Exception as exc:  # defensive: keep the interactive session alive
        return f"Unexpected error during path calculation: {exc}"

    try:
        content = format_report(query, path, fmt)
    except ValueError as exc:
        return str(exc)

    print(content)
    if output_file:
        try:
            write_report(content, output_file)
            print(f"Result written to {output_file}")
        except OSError as exc:
            return f"Could not write output file '{output_file}': {exc}"
    return None


def run_interactive(
    network: SubwayNetwork,
    mode: str,
    max_transfers: Optional[int],
    preferences: List[str],
    fmt: str,
    output_file: Optional[str],
) -> int:
    """Run the continuous query loop until the user quits."""
    print("Beijing Subway Fare Calculation System")
    print(HELP_TEXT)
    while True:
        try:
            raw = input("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        lowered = text.lower()
        if lowered in EXIT_WORDS:
            break
        if lowered in HELP_WORDS:
            print(HELP_TEXT)
            continue
        error = handle_query(
            network, text, mode, max_transfers, preferences, fmt, output_file
        )
        if error:
            print(f"Error: {error}")
    print("Goodbye.")
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        network = DataManager().build_network()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_data_check(network)

    preferences = resolve_line_preferences(network, args.line_preference)
    return run_interactive(
        network,
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferences=preferences,
        fmt=args.format,
        output_file=args.output_file,
    )
