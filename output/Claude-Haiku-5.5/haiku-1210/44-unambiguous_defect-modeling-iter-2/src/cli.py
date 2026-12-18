"""Command-line interface for the Beijing Subway fare calculation system.

Usage examples:
    python src/main.py
    python src/main.py --mode least_transfer --format json --output_file out/result.json
    python src/main.py --max_transfers 2 --line_preference "Line 1"
    python src/main.py --check_data
"""

import argparse
import re
import sys

from data_loader import DataLoadError
from data_manager import DataManager
from integrity import IntegrityChecker
from pathfinding import MODES, PathfindingConfig
from query import PathQueryService, QueryError
from report import format_json, format_text, write_report

SEPARATOR_PATTERN = re.compile(r"[;；,，]")
EXIT_COMMANDS = ("q", "quit", "exit")
HELP_COMMANDS = ("help", "?")
PROMPT = "Enter query 'Starting Station; Ending Station' (q to quit): "


class InputFormatError(ValueError):
    """The user input does not follow the 'Start; End' format."""


def parse_query_input(text: str):
    """Split user input into (starting station, ending station).

    Raises:
        InputFormatError: If the input does not contain exactly two non-empty parts.
    """
    parts = SEPARATOR_PATTERN.split(text)
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise InputFormatError(
            "Input format incorrect, please use 'Starting Station; Ending Station' format")
    return parts[0].strip(), parts[1].strip()


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation and route query system.")
    parser.add_argument("--output_file", default=None,
                        help="write each query result to this file (overwritten per query)")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=MODES, default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def run_integrity_check(manager: DataManager) -> bool:
    """Run and print the data integrity check. Returns True if all checks pass."""
    checker = IntegrityChecker(manager)
    checker.run()
    print(checker.format())
    return checker.all_ok


def answer_query(service: PathQueryService, text: str, config: PathfindingConfig, args) -> None:
    """Process one query line and print the result (and optionally export it)."""
    try:
        start, end = parse_query_input(text)
    except InputFormatError as exc:
        print(f"Error: {exc}")
        return
    try:
        path = service.query(start, end, config)
    except QueryError as exc:
        print(f"Error: {exc}")
        return
    except Exception as exc:  # defensive: never crash the interactive loop
        print(f"Error: unexpected failure while answering the query: {exc}")
        return

    content = format_json(path) if args.format == "json" else format_text(path)
    print(content)

    if args.output_file:
        try:
            write_report(content, args.output_file)
            print(f"Result written to {args.output_file}")
        except OSError as exc:
            print(f"Error: cannot write output file '{args.output_file}': {exc}")


def main(argv=None, input_func=input) -> int:
    """Entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    manager = DataManager()
    try:
        manager.load()
    except DataLoadError as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return 0 if run_integrity_check(manager) else 1

    preferences = []
    if args.line_preference:
        canonical = manager.find_line(args.line_preference)
        if canonical is None:
            print(f"Error: line preference '{args.line_preference}' does not match any subway line",
                  file=sys.stderr)
            return 2
        preferences = [canonical]

    try:
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                                   preferred_lines=preferences)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    service = PathQueryService(manager)
    print("Beijing Subway fare calculation system. Type 'help' for usage.")
    while True:
        try:
            raw = input_func(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        lowered = text.lower()
        if lowered in EXIT_COMMANDS:
            break
        if lowered in HELP_COMMANDS:
            print("Enter a starting station and an ending station separated by ';' "
                  "(or ',').")
            print("Example: <Starting Station>; <Ending Station>")
            print("Commands: help, q (quit)")
            continue
        answer_query(service, text, config, args)
    return 0
