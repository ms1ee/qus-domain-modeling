"""Command-line interface: argument parsing, interactive query loop, data check."""

import argparse
import re
import sys

from errors import DataError, InputFormatError, SubwayError
from network import SubwayNetwork
from pathfinding import VALID_MODES, PathfindingConfig
from query import run_query
from report import format_json, format_text

PROMPT = "Enter query as 'Starting Station; Ending Station' (or 'q' to quit): "
EXIT_WORDS = {"q", "quit", "exit"}
# Accepts ';' or ',' (and full-width variants) as the separator.
SEPARATOR_PATTERN = re.compile(r"[;,\uff1b\uff0c]")


def parse_query_input(text):
    """Split a 'Starting Station; Ending Station' input line.

    Raises:
        InputFormatError: If the input does not contain exactly two non-empty parts.
    """
    parts = [part.strip() for part in SEPARATOR_PATTERN.split(text)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise InputFormatError(
            "Input format incorrect, please use 'Starting Station; Ending Station' format"
        )
    return parts[0], parts[1]


def parse_line_preference(value):
    """Parse the --line_preference argument (comma-separated line names)."""
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI)."
    )
    parser.add_argument("--output_file", default=None,
                        help="Export query results to this file.")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="Output format (default: text).")
    parser.add_argument("--mode", choices=list(VALID_MODES), default="shortest_distance",
                        help="Path query mode (default: shortest_distance).")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of allowed transfers.")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line(s), e.g. 'Line 1' (comma-separated for several).")
    parser.add_argument("--check_data", action="store_true",
                        help="Run data integrity checks and exit.")
    return parser


def run_data_check(network):
    """Print the integrity report. Returns 0 if no issues were found, otherwise 1."""
    report = network.check_integrity()
    total = 0
    for category, messages in report.items():
        print(f"[{category}]")
        if not messages:
            print("  OK")
        for message in messages:
            print(f"  - {message}")
        total += len(messages)
    print(f"Data check finished: {total} issue(s) found.")
    return 0 if total == 0 else 1


class _OutputWriter:
    """Writes query results to a file; the first write truncates, later writes append."""

    def __init__(self, path):
        self.path = path
        self._started = False

    def write(self, text):
        if not self.path:
            return
        mode = "a" if self._started else "w"
        try:
            with open(self.path, mode, encoding="utf-8") as handle:
                handle.write(text + "\n\n")
        except OSError as exc:
            print(f"Warning: could not write output file: {exc}", file=sys.stderr)
            return
        self._started = True


def run_session(network, config, fmt, output_file=None, input_func=input):
    """Run the continuous query loop until the user quits or input ends.

    Returns:
        int: Process exit code (0 on normal termination).
    """
    writer = _OutputWriter(output_file)
    while True:
        try:
            raw = input_func(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break

        try:
            origin_input, destination_input = parse_query_input(text)
            result = run_query(network, origin_input, destination_input, config)
        except InputFormatError as exc:
            print(f"Error: {exc}")
        except SubwayError as exc:
            print(f"Error: {exc}")
        except Exception as exc:  # last-resort guard to keep the session alive
            print(f"Unexpected error while processing the query: {exc}")
        else:
            rendered = format_json(result) if fmt == "json" else format_text(result)
            print(rendered)
            print()
            writer.write(rendered)
    return 0


def main(argv=None):
    """Entry point for the CLI. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        network = SubwayNetwork()
    except (OSError, ValueError, DataError) as exc:
        print(f"Failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_data_check(network)

    preferred = parse_line_preference(args.line_preference)
    known = {line.lower() for line in network.line_names()}
    for line in preferred:
        if line.lower() not in known:
            print(f"Warning: line '{line}' is not a known subway line; preference ignored for it.")

    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except ValueError as exc:
        parser.error(str(exc))
        return 2

    print("Beijing Subway Fare Calculation System")
    print("Type a query such as 'Station A; Station B'. Enter 'q' to quit.")
    return run_session(network, config, args.format, args.output_file)
