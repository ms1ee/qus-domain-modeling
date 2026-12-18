"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import re
import sys
from typing import Callable, List, Optional, Sequence, Tuple

from data_manager import DataManager
from integrity_checker import DataIntegrityChecker
from models import (
    FareCalculationError,
    InputValidationError,
    PathNotFoundError,
    Query,
    SubwayError,
)
from pathfinding import VALID_MODES
from report_generator import ReportGenerator
from route_planner import RoutePlanner

# Accepted separators between the starting and ending station.
SEPARATOR_PATTERN = re.compile(r"\s*[;；,，]\s*")
EXIT_COMMANDS = ("q", "quit", "exit")
PROMPT = "Enter route as 'Starting Station; Ending Station' (or 'q' to quit): "


def parse_route_input(text: str) -> Tuple[str, str]:
    """Split user input into (starting station, ending station).

    Raises:
        InputValidationError: If the input does not contain exactly two
            non-empty station names separated by a supported separator.
    """
    stripped = text.strip()
    parts = SEPARATOR_PATTERN.split(stripped) if stripped else []
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise InputValidationError(
            "Input format incorrect, please use 'Starting Station; Ending Station' format"
        )
    return parts[0].strip(), parts[1].strip()


def _non_negative_int(value: str) -> int:
    """argparse type helper that accepts only non-negative integers."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: '{value}'") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value must be non-negative")
    return number


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="beijing_subway_fare",
        description="Beijing Subway shortest-path and fare calculator.",
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="File to which query results are exported (overwritten each query).",
    )
    parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="Output format: text or json (default: text).",
    )
    parser.add_argument(
        "--mode",
        choices=list(VALID_MODES),
        default="shortest_distance",
        help="Path query mode (default: shortest_distance).",
    )
    parser.add_argument(
        "--max_transfers",
        type=_non_negative_int,
        default=None,
        help="Maximum number of transfers allowed.",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help="Preferred line(s), e.g. 'Line 1' or 'Line 1,Line 2'.",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="Run the data integrity check and exit.",
    )
    return parser


class SubwayCLI:
    """Interactive session that answers route queries until the user quits."""

    def __init__(
        self,
        args: argparse.Namespace,
        data_manager: Optional[DataManager] = None,
        input_func: Callable[[str], str] = input,
    ) -> None:
        self.args = args
        self.data_manager = data_manager
        self.input_func = input_func
        self.results: List[Tuple[Query, object]] = []

    def run(self) -> int:
        """Run the program according to the parsed arguments.

        Returns:
            Process exit code (0 success, 1 data/check failure, 2 usage error).
        """
        try:
            if self.data_manager is None:
                self.data_manager = DataManager()
        except SubwayError as exc:
            print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
            return 1

        if self.args.check_data:
            return self._run_check()

        if self.args.max_transfers is not None and self.args.max_transfers < 0:
            print("Error: --max_transfers must be non-negative", file=sys.stderr)
            return 2

        planner = RoutePlanner(self.data_manager)
        try:
            planner.resolve_preferred_lines(self.args.line_preference)
        except InputValidationError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2

        report = ReportGenerator(self.args.format, self.args.output_file)
        self._print_banner()
        return self._query_loop(planner, report)

    def _run_check(self) -> int:
        """Execute the data integrity check and print the report."""
        checker = DataIntegrityChecker(self.data_manager)
        passed = checker.run()
        print(checker.report())
        return 0 if passed else 1

    def _print_banner(self) -> None:
        """Show the session settings and input instructions."""
        print("Beijing Subway Fare Calculation System")
        print(f"Mode: {self.args.mode}  Format: {self.args.format}")
        if self.args.max_transfers is not None:
            print(f"Max transfers: {self.args.max_transfers}")
        if self.args.line_preference:
            print(f"Line preference: {self.args.line_preference}")
        if self.args.output_file:
            print(f"Output file: {self.args.output_file}")
        print("Separate stations with ';' (or ','), e.g. 'Xizhimen; Dongzhimen'.")

    def _query_loop(self, planner: RoutePlanner, report: ReportGenerator) -> int:
        """Read and answer queries until the user quits or input ends."""
        while True:
            try:
                raw = self.input_func(PROMPT)
            except (EOFError, KeyboardInterrupt):
                print()
                break

            text = raw.strip()
            if not text:
                continue
            if text.lower() in EXIT_COMMANDS:
                break

            try:
                query = self._build_query(text)
                path = planner.plan(query)
            except InputValidationError as exc:
                print(f"Input error: {exc}")
                continue
            except PathNotFoundError as exc:
                print(f"Path error: {exc}")
                continue
            except FareCalculationError as exc:
                print(f"Fare calculation error: {exc}")
                continue
            except SubwayError as exc:
                print(f"Error: {exc}")
                continue
            except Exception as exc:  # defensive: keep the session alive
                print(f"Unexpected error while calculating the route: {exc}")
                continue

            print(report.generate(query, path))
            self.results.append((query, path))

            if report.outputFile:
                try:
                    report.write(self.results)
                except SubwayError as exc:
                    print(f"Error: {exc}")
        return 0

    def _build_query(self, text: str) -> Query:
        """Parse and standardize user input into a Query."""
        start_raw, end_raw = parse_route_input(text)
        dm = self.data_manager
        start = dm.standardize_station_name(start_raw)
        if start is None:
            raise InputValidationError(
                f"Starting station '{start_raw}' does not exist, please check the station name"
            )
        end = dm.standardize_station_name(end_raw)
        if end is None:
            raise InputValidationError(
                f"Ending station '{end_raw}' does not exist, please check the station name"
            )
        if start == end:
            raise InputValidationError("Starting station cannot be the same as the ending station")
        return Query(
            startStation=start,
            endStation=end,
            mode=self.args.mode,
            maxTransfers=self.args.max_transfers,
            linePreference=self.args.line_preference,
        )


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    return SubwayCLI(args).run()
