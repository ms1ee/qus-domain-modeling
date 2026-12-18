"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import re
import sys

from data_loader import DATA_FILE_PATH
from data_manager import DataManager
from integrity_checker import DataIntegrityChecker
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES
from query_service import Query, QueryError, run_query
from reporting import render, write_report

FORMAT_ERROR_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
INPUT_PROMPT = "Query (Starting Station; Ending Station, or 'quit' to exit): "
SEPARATOR_PATTERN = re.compile(r"[;；,，]")
EXIT_COMMANDS = ("q", "quit", "exit")
OUTPUT_FORMATS = ("text", "json")


def non_negative_int(value):
    """argparse type: a non-negative integer."""
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError(f"invalid integer value: {value!r}")
    if number < 0:
        raise argparse.ArgumentTypeError("value must be >= 0")
    return number


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="beijing_subway_fare",
        description="Beijing Subway fare calculator with shortest path search.")
    parser.add_argument("--output_file", default=None,
                        help="write the latest query result to this file")
    parser.add_argument("--format", choices=OUTPUT_FORMATS, default="text",
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=non_negative_int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def parse_query_input(text):
    """Split 'Starting Station; Ending Station' into two station names.

    Raises:
        ValueError: if the input does not contain exactly two non-empty parts.
    """
    parts = SEPARATOR_PATTERN.split(text)
    if len(parts) != 2:
        raise ValueError(FORMAT_ERROR_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise ValueError(FORMAT_ERROR_MESSAGE)
    return start, end


class CommandLineInterface:
    """Interactive query loop supporting continuous queries."""

    def __init__(self, args, network, input_func=input, out=None):
        self.output_file = args.output_file
        self.output_format = args.format
        self.mode = args.mode
        self.max_transfers = args.max_transfers
        self.line_preference = args.line_preference
        self.check_data = args.check_data
        self.network = network
        self.input_func = input_func
        self.out = out if out is not None else sys.stdout

    def _print(self, message):
        print(message, file=self.out)

    def run(self):
        """Run the query loop until the user quits. Returns the exit code."""
        self._print("Beijing Subway fare calculator")
        self._print(f"Mode: {self.mode}  Format: {self.output_format}")
        while True:
            try:
                text = self.input_func(INPUT_PROMPT)
            except (EOFError, KeyboardInterrupt):
                self._print("")
                break
            text = (text or "").strip()
            if not text:
                continue
            if text.lower() in EXIT_COMMANDS:
                break
            self.process_query(text)
        return 0

    def process_query(self, text):
        """Handle one 'start; end' query. Returns True on success."""
        try:
            start, end = parse_query_input(text)
        except ValueError as exc:
            self._print(f"Error: {exc}")
            return False

        query = Query(
            start=start,
            end=end,
            mode=self.mode,
            max_transfers=self.max_transfers,
            line_preference=self.line_preference,
        )
        try:
            route = run_query(self.network, query)
        except QueryError as exc:
            self._print(f"Error: {exc}")
            return False
        except Exception as exc:  # defensive: unexpected path calculation failure
            self._print(f"Error: path calculation failed: {exc}")
            return False

        try:
            content = render(route, self.output_format)
        except Exception as exc:
            self._print(f"Error: report generation failed: {exc}")
            return False

        if self.output_file:
            try:
                saved = write_report(content, self.output_file)
                self._print(f"Result written to {saved}")
            except OSError as exc:
                self._print(f"Error: cannot write output file: {exc}")
                return False
        else:
            self._print(content)
        return True


def main(argv=None, input_func=input, out=None):
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    out = out if out is not None else sys.stdout

    try:
        manager = DataManager(DATA_FILE_PATH)
        network = manager.load()
    except Exception as exc:
        print(f"Error: failed to load subway data: {exc}", file=out)
        return 1

    if args.check_data:
        checker = DataIntegrityChecker(network)
        passed = checker.run_all_checks()
        print(checker.report(), file=out)
        return 0 if passed else 1

    if args.line_preference is not None and network.find_line(args.line_preference) is None:
        print(f"Error: Line preference '{args.line_preference}' does not exist", file=out)
        return 2

    cli = CommandLineInterface(args, network, input_func=input_func, out=out)
    return cli.run()
