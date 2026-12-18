"""Command-line interface for the Beijing Subway fare calculation system.

Usage examples:
    python main.py
    python main.py --mode least_transfer --format json --output_file out/result.json
    python main.py --max_transfers 2 --line_preference "Line 1"
    python main.py --check_data
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Callable, Optional, Sequence, TextIO, Tuple

from data_integrity import DataIntegrityChecker
from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from models import Query
from path_report import SUPPORTED_FORMATS, render, write_report
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES
from query_service import QueryError, run_query, validate_query
from subway_network import LineNotFoundError, SubwayNetwork

SEPARATORS = (";", "；", ",", "，")
QUIT_COMMANDS = ("q", "quit", "exit")
HELP_COMMANDS = ("h", "help", "?")
INPUT_FORMAT_ERROR = "Input format incorrect, please use 'Starting Station; Ending Station' format"
DATA_FILE_NAME = os.path.basename(DATA_FILE_PATH)

HELP_TEXT = """Commands:
  <Starting Station>; <Ending Station>   query the route and fare
  help                                   show this help
  quit / exit / q                        leave the program
Accepted separators: ';' or ',' (full-width forms are also accepted)."""


class InputFormatError(ValueError):
    """Raised when a query line does not follow the expected format."""


def parse_query_text(text: str) -> Tuple[str, str]:
    """Split a ``Starting Station; Ending Station`` line into two station names.

    Raises:
        InputFormatError: If the separator or the station names are missing.
    """
    for separator in SEPARATORS:
        if separator in text:
            parts = text.split(separator)
            if len(parts) == 2 and parts[0].strip() and parts[1].strip():
                return parts[0].strip(), parts[1].strip()
            raise InputFormatError(INPUT_FORMAT_ERROR)
    raise InputFormatError(INPUT_FORMAT_ERROR)


def _non_negative_int(value: str) -> int:
    """argparse type for non-negative integers."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: {value!r}") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("--max_transfers must be non-negative")
    return number


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation system (command-line interface).",
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="write each query result to this file (overwritten by each query)",
    )
    parser.add_argument(
        "--format",
        dest="output_format",
        choices=SUPPORTED_FORMATS,
        default="text",
        help="output format: text or json (default: text)",
    )
    parser.add_argument(
        "--mode",
        choices=VALID_MODES,
        default=MODE_SHORTEST_DISTANCE,
        help="path query mode (default: shortest_distance)",
    )
    parser.add_argument(
        "--max_transfers",
        type=_non_negative_int,
        default=None,
        help="maximum number of line transfers allowed (default: unlimited)",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help="preferred line, e.g. 'Line 1'; other lines are penalised",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="run the data integrity check and exit",
    )
    return parser


class SubwayCLI:
    """Interactive query loop with real-time input validation and error handling."""

    def __init__(
        self,
        network: SubwayNetwork,
        output_file: Optional[str] = None,
        output_format: str = "text",
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        line_preference: Optional[str] = None,
        out: Optional[TextIO] = None,
        err: Optional[TextIO] = None,
        input_func: Callable[[str], str] = input,
    ) -> None:
        self.network = network
        self.output_file = output_file
        self.output_format = output_format
        self.mode = mode
        self.max_transfers = max_transfers
        self.line_preference = line_preference
        self.out = out or sys.stdout
        self.err = err or sys.stderr
        self.input_func = input_func

    # ----- main loop ---------------------------------------------------------
    def run(self) -> int:
        """Run the continuous query loop until the user quits or input ends."""
        self._print(f"Beijing Subway fare calculator ({self.network.station_count} stations loaded).")
        self._print("Enter 'Starting Station; Ending Station' to query, 'help' for help, 'quit' to exit.")
        while True:
            try:
                raw = self.input_func("Query> ")
            except (EOFError, KeyboardInterrupt):
                self._print("\nGoodbye.")
                return 0
            text = raw.strip()
            if not text:
                continue
            lowered = text.lower()
            if lowered in QUIT_COMMANDS:
                self._print("Goodbye.")
                return 0
            if lowered in HELP_COMMANDS:
                self._print(HELP_TEXT)
                continue
            self.handle_query_text(text)

    def handle_query_text(self, text: str) -> bool:
        """Process one query line. Returns True on success."""
        try:
            start_raw, end_raw = parse_query_text(text)
        except InputFormatError as exc:
            self._error(str(exc))
            return False
        try:
            self.execute(start_raw, end_raw)
            return True
        except QueryError as exc:
            self._error(str(exc))
        except OSError as exc:
            self._error(f"Failed to write output file: {exc}")
        except Exception as exc:  # last-resort guard keeps the session alive
            self._error(f"Unexpected error while processing the query: {exc}")
        return False

    def execute(self, start_raw: str, end_raw: str) -> str:
        """Validate, compute, render and optionally export one query."""
        start, end = validate_query(self.network, start_raw, end_raw)
        query = Query(
            start_station=start,
            end_station=end,
            mode=self.mode,
            max_transfers=self.max_transfers,
            line_preference=self.line_preference,
        )
        path = run_query(self.network, query)
        content = render(query, path, self.output_format)
        self._print(content)
        if self.output_file:
            saved = write_report(content, self.output_file)
            self._print(f"Report saved to {saved}")
        return content

    # ----- helpers -----------------------------------------------------------
    def _print(self, message: str) -> None:
        print(message, file=self.out)

    def _error(self, message: str) -> None:
        print(f"Error: {message}", file=self.err)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
        network = SubwayNetwork.from_data(data, data_source=DATA_FILE_NAME)
    except (DataLoadError, ValueError, KeyError, TypeError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = DataIntegrityChecker(network).run()
        print(report.to_text())
        return 0 if report.is_valid else 1

    try:
        preferred = network.resolve_line(args.line_preference) if args.line_preference else None
    except LineNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    cli = SubwayCLI(
        network,
        output_file=args.output_file,
        output_format=args.output_format,
        mode=args.mode,
        max_transfers=args.max_transfers,
        line_preference=preferred,
    )
    try:
        return cli.run()
    except KeyboardInterrupt:
        print("\nInterrupted. Goodbye.")
        return 130
