"""Command-line interface for the Beijing Subway fare calculation system."""

from __future__ import annotations

import argparse
import re
import sys
from typing import List, Optional, Sequence, Tuple

from data_loader import load_subway_data
from data_manager import check_data_integrity, format_integrity_report
from models import line_key
from network import SubwayNetwork
from pathfinding import MODES
from pathfinding_config import PathfindingConfig
from report import render, write_output
from route_service import QueryError, find_route

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_WORDS = ("quit", "exit", "q")
_SEPARATOR_RE = re.compile(r"[;；,，]")


class InputFormatError(ValueError):
    """Raised when a query line does not follow the 'start; end' format."""


def parse_station_pair(text: str) -> Tuple[str, str]:
    """Split a query line into starting and ending station names.

    Accepted separators are ';', '；', ',' and '，'.

    Raises:
        InputFormatError: If the line does not contain exactly two non-empty parts.
    """
    parts = _SEPARATOR_RE.split(text)
    if len(parts) != 2:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    return start, end


def parse_line_preference(value: Optional[str]) -> List[str]:
    """Parse a comma separated list of preferred line names."""
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation system (interactive CLI).",
        epilog="Enter queries as 'Starting Station; Ending Station'. Type 'quit' to exit.",
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="write the result of each query to this file (overwritten by each query)",
    )
    parser.add_argument(
        "--format",
        dest="format",
        choices=("text", "json"),
        default="text",
        help="output format: text or json (default: text)",
    )
    parser.add_argument(
        "--mode",
        choices=MODES,
        default="shortest_distance",
        help="path query mode (default: shortest_distance)",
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
        help="preferred line(s), e.g. 'Line 1' or 'Line 1,Line 2'",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="run the data integrity check and exit",
    )
    return parser


def _run_check() -> int:
    """Execute the data integrity check and return an exit code."""
    try:
        network = SubwayNetwork(load_subway_data())
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print("Error: failed to load subway data: %s" % exc, file=sys.stderr)
        return 1
    report = check_data_integrity(network)
    print(format_integrity_report(report))
    return 0 if report.ok else 1


def run_query(network: SubwayNetwork, text: str, config: PathfindingConfig, fmt: str) -> str:
    """Parse, validate, calculate and render one query.

    Raises:
        InputFormatError: If the input format is wrong.
        QueryError: If validation or calculation fails.
    """
    start, end = parse_station_pair(text)
    result = find_route(network, start, end, config)
    return render(result, fmt)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Entry point for the CLI.

    Returns:
        Process exit code (0 for success).
    """
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must not be negative")

    if args.check_data:
        return _run_check()

    try:
        network = SubwayNetwork(load_subway_data())
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print("Error: failed to load subway data: %s" % exc, file=sys.stderr)
        return 1

    preferred = parse_line_preference(args.line_preference)
    known_lines = {line_key(line) for line in network.line_names()}
    for line in preferred:
        if line_key(line) not in known_lines:
            print("Warning: line '%s' is not in the dataset; the preference will have no effect." % line)

    config = PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
    )

    print("Beijing Subway Fare Calculation System")
    print("Mode: %s | Format: %s" % (args.mode, args.format))
    print("Enter a query as 'Starting Station; Ending Station' ('quit' to exit).")

    while True:
        try:
            raw = input("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break

        try:
            output = run_query(network, text, config, args.format)
        except InputFormatError as exc:
            print("Error: %s" % exc)
            continue
        except QueryError as exc:
            print("Error: %s" % exc)
            continue
        except Exception as exc:  # defensive: keep the session alive
            print("Error: unexpected failure while processing the query: %s" % exc)
            continue

        print(output)
        if args.output_file:
            try:
                write_output(output, args.output_file)
                print("Result saved to %s" % args.output_file)
            except OSError as exc:
                print("Error: could not write output file: %s" % exc)

    return 0
