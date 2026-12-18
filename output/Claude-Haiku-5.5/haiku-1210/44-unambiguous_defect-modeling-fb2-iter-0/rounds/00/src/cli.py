"""Command-line interface of the Beijing Subway fare calculation system."""
from __future__ import annotations

import argparse
import re
import sys
from typing import Optional, TextIO, Tuple

from data_loader import DATA_FILE_PATH, DataLoadError
from data_manager import DataManager
from network import SubwayNetwork
from pathfinding import MODE_COMPREHENSIVE, VALID_MODES
from reporting import FORMAT_JSON, FORMAT_TEXT, create_report, write_report
from route_planner import RouteError, plan_route

INPUT_SEPARATOR = ";"
_SEPARATOR_RE = re.compile(r"[;；,，]")
EXIT_WORDS = ("q", "quit", "exit")
FORMAT_ERROR_MESSAGE = (
    "Input format incorrect, please use 'Starting Station; Ending Station' format")


class QueryError(Exception):
    """Raised when user input fails validation."""


def parse_query(text: str) -> Tuple[str, str]:
    """Split 'Starting Station; Ending Station' into its two parts."""
    parts = [part.strip() for part in _SEPARATOR_RE.split(text)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise QueryError(FORMAT_ERROR_MESSAGE)
    return parts[0], parts[1]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation system (interactive CLI).")
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", dest="format", choices=[FORMAT_TEXT, FORMAT_JSON],
                        default=FORMAT_TEXT, help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_COMPREHENSIVE,
                        help="path query mode (default: comprehensive)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


class SubwayCLI:
    """Interactive query loop supporting repeated queries in one session."""

    def __init__(self, network: SubwayNetwork, output_file: Optional[str], fmt: str,
                 mode: str, max_transfers: Optional[int], line_preference: Optional[str],
                 stdin: Optional[TextIO] = None, stdout: Optional[TextIO] = None) -> None:
        self.network = network
        self.output_file = output_file
        self.fmt = fmt
        self.mode = mode
        self.max_transfers = max_transfers
        self.line_preference = line_preference
        self.stdin = stdin if stdin is not None else sys.stdin
        self.stdout = stdout if stdout is not None else sys.stdout

    def _print(self, message: str) -> None:
        self.stdout.write(message + "\n")
        self.stdout.flush()

    def validate_query(self, start_raw: str, end_raw: str) -> Tuple[str, str]:
        """Standardize station names and check existence and logic."""
        start = self.network.canonical_name(start_raw)
        if start is None:
            raise QueryError(
                f"Starting station '{start_raw}' does not exist, please check the station name")
        end = self.network.canonical_name(end_raw)
        if end is None:
            raise QueryError(
                f"Ending station '{end_raw}' does not exist, please check the station name")
        if start == end:
            raise QueryError("Starting station cannot be the same as the ending station")
        return start, end

    def run_query(self, text: str) -> bool:
        """Process one query line. Returns True if it completed successfully."""
        try:
            start_raw, end_raw = parse_query(text)
            start, end = self.validate_query(start_raw, end_raw)
        except QueryError as exc:
            self._print(f"Error: {exc}")
            return False

        try:
            route = plan_route(self.network, start, end, mode=self.mode,
                               max_transfers=self.max_transfers,
                               line_preference=self.line_preference)
        except RouteError as exc:
            self._print(f"Error: {exc}")
            return False

        try:
            report = create_report(route, self.fmt)
            self._print(report.content)
            if self.output_file:
                write_report(report, self.output_file, append=True)
                self._print(f"Result written to {self.output_file}")
        except (OSError, ValueError) as exc:
            self._print(f"Error: failed to produce or export report: {exc}")
            return False
        return True

    def run(self) -> int:
        """Run the interactive loop until EOF or an exit word is entered."""
        self._print("Beijing Subway fare calculator")
        self._print(f"Enter a query as 'Starting Station{INPUT_SEPARATOR} Ending Station'"
                    " (or 'q' to quit).")
        while True:
            self.stdout.write("> ")
            self.stdout.flush()
            line = self.stdin.readline()
            if line == "":  # EOF
                self._print("")
                break
            text = line.strip()
            if not text:
                continue
            if text.lower() in EXIT_WORDS:
                break
            self.run_query(text)
        return 0


def main(argv: Optional[list] = None) -> int:
    """Entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    manager = DataManager(DATA_FILE_PATH)
    try:
        manager.load()
    except (DataLoadError, OSError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1
    network = manager.network
    assert network is not None

    if args.check_data:
        passed = manager.validate()
        print(manager.checker.report())
        return 0 if passed else 1

    line_preference = None
    if args.line_preference is not None:
        line_preference = network.resolve_line(args.line_preference)
        if line_preference is None:
            parser.error(f"unknown line '{args.line_preference}'; available lines: "
                         + ", ".join(network.line_names()))

    cli = SubwayCLI(network, args.output_file, args.format, args.mode,
                    args.max_transfers, line_preference)
    return cli.run()
