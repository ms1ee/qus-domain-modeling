"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import re
import sys

from data_loader import DATA_FILE_PATH, DataLoadError
from integrity import DataIntegrityChecker
from network import SubwayNetwork
from pathfinding import (
    DEFAULT_MAX_TRANSFERS,
    MODE_COMPREHENSIVE,
    VALID_MODES,
    NoPathError,
    PathfindingConfig,
)
from query import QueryError, query_route
from report import FORMAT_TEXT, VALID_FORMATS, render_report, write_report

QUIT_COMMANDS = ("q", "quit", "exit")
# Accepts ';' (preferred) as well as common comma variants as separators.
SEPARATOR_PATTERN = re.compile(r"[;；,，]")
INPUT_FORMAT_HINT = (
    "Input format incorrect, please use 'Starting Station; Ending Station' format"
)

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2


class InputFormatError(ValueError):
    """Raised when a query line does not contain exactly two station names."""


def parse_args(argv=None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation and route query tool."
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=VALID_FORMATS, default=FORMAT_TEXT,
                        help="output format: text or json")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_COMPREHENSIVE,
                        help="path query mode")
    parser.add_argument("--max_transfers", type=int, default=DEFAULT_MAX_TRANSFERS,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), comma separated, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser.parse_args(argv)


def parse_query_input(text: str):
    """Split a 'Start; End' query into two station names.

    Raises:
        InputFormatError: If the text does not contain exactly two non-empty parts.
    """
    parts = [part.strip() for part in SEPARATOR_PATTERN.split(text)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise InputFormatError(INPUT_FORMAT_HINT)
    return parts[0], parts[1]


def build_config(args, network):
    """Create a :class:`PathfindingConfig` from CLI arguments.

    Returns:
        ``(config, warnings)`` where warnings lists ignored preferences.

    Raises:
        ValueError: On invalid option values.
    """
    if args.max_transfers < 0:
        raise ValueError("--max_transfers must be a non-negative integer")
    warnings = []
    preferred = []
    if args.line_preference:
        for raw in args.line_preference.split(","):
            raw = raw.strip()
            if not raw:
                continue
            canonical = network.resolve_line(raw)
            if canonical is None:
                warnings.append(f"Warning: line '{raw}' not found in data, ignored")
            else:
                preferred.append(canonical)
    config = PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
    )
    return config, warnings


def run_single_query(network, text: str, config: PathfindingConfig, fmt: str) -> str:
    """Parse one query line, compute the route and return the rendered report."""
    start, end = parse_query_input(text)
    result = query_route(network, start, end, config)
    return render_report(result, fmt)


def _print_help() -> None:
    print("Enter a query in the form 'Starting Station; Ending Station'.")
    print("Type 'q' to quit.")


def main(argv=None) -> int:
    """Program entry point. Returns a process exit code."""
    args = parse_args(argv)

    try:
        network = SubwayNetwork.load(DATA_FILE_PATH)
    except (DataLoadError, KeyError, TypeError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return EXIT_ERROR

    if args.check_data:
        checker = DataIntegrityChecker(network)
        passed = checker.run_all()
        print(checker.last_check_result)
        return EXIT_OK if passed else EXIT_ERROR

    try:
        config, warnings = build_config(args, network)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return EXIT_USAGE

    for message in warnings:
        print(message)

    if args.output_file:
        try:
            write_report("", args.output_file, append=False)
        except OSError as exc:
            print(f"Error: cannot write output file: {exc}", file=sys.stderr)
            return EXIT_ERROR

    print("Beijing Subway fare calculator")
    _print_help()

    while True:
        try:
            text = input("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = text.strip()
        if not text:
            continue
        if text.lower() in QUIT_COMMANDS:
            break

        try:
            content = run_single_query(network, text, config, args.format)
        except InputFormatError as exc:
            print(f"Error: {exc}")
            continue
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except NoPathError as exc:
            print(f"Path error: {exc}")
            continue
        except Exception as exc:  # path or fare calculation failure
            print(f"Calculation error: {exc}")
            continue

        print(content)
        if args.output_file:
            try:
                write_report(content + "\n", args.output_file, append=True)
            except OSError as exc:
                print(f"Error: cannot write output file: {exc}")

    return EXIT_OK
