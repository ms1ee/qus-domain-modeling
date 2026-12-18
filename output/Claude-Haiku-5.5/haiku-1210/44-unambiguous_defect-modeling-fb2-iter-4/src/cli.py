"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import re

from data_manager import DataIntegrityChecker, DataManager, StationNotFoundError
from fare_calculator import Sum_money  # noqa: F401  (fare is computed through path_report)
from path_report import export_report, format_report, summarize_route
from pathfinding import (
    MODE_SHORTEST_DISTANCE,
    VALID_MODES,
    PathfindingConfig,
    PathNotFoundError,
    compute_route,
)

# Accepted separators between starting and ending station.
SEPARATOR_PATTERN = re.compile(r"\s*[;；,，]\s*")
EXIT_COMMANDS = {"quit", "exit", "q"}

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class InputFormatError(Exception):
    """Raised when a query line does not contain exactly two station names."""


def parse_query(text):
    """Split a query line into (start, end) station names.

    Raises:
        InputFormatError: If the line does not have exactly two non-empty parts.
    """
    parts = [part.strip() for part in SEPARATOR_PATTERN.split(text.strip())]
    if len(parts) != 2 or not all(parts):
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    return parts[0], parts[1]


def parse_line_preference(value):
    """Turn a comma-separated preference string into a list of line names."""
    if not value:
        return []
    return [part.strip() for part in str(value).split(",") if part.strip()]


class CLI:
    """Command-line driver.

    Attributes:
        output_file: Path to append query results to, or None.
        format: Output format, "text" or "json".
        mode: Path query mode.
        max_transfers: Maximum transfer limit, or None.
        line_preference: Raw line preference string, or None.
        check_data: Whether to run the data integrity check and exit.
    """

    def __init__(self):
        self.output_file = None
        self.format = "text"
        self.mode = MODE_SHORTEST_DISTANCE
        self.max_transfers = None
        self.line_preference = None
        self.check_data = False
        self.manager = None
        self.config = None

    # ---------------------------------------------------------- arguments
    def build_parser(self):
        """Create the argument parser."""
        parser = argparse.ArgumentParser(
            prog="beijing_subway_fare",
            description="Beijing Subway fare calculation system (interactive query mode).",
        )
        parser.add_argument("--output_file", default=None,
                            help="append query results to this file")
        parser.add_argument("--format", choices=["text", "json"], default="text",
                            help="output format (default: text)")
        parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_SHORTEST_DISTANCE,
                            help="path query mode (default: shortest_distance)")
        parser.add_argument("--max_transfers", type=int, default=None,
                            help="maximum number of transfers allowed")
        parser.add_argument("--line_preference", default=None,
                            help="preferred line(s), comma separated, e.g. \"Line 1\"")
        parser.add_argument("--check_data", action="store_true",
                            help="run the data integrity check and exit")
        return parser

    def parse_arguments(self, argv=None):
        """Parse command-line arguments and store them on the instance."""
        args = self.build_parser().parse_args(argv)
        self.output_file = args.output_file
        self.format = args.format
        self.mode = args.mode
        self.max_transfers = args.max_transfers
        self.line_preference = args.line_preference
        self.check_data = args.check_data
        return args

    def build_config(self):
        """Create a PathfindingConfig from the current settings.

        Raises:
            ValueError: If the settings are invalid.
        """
        return PathfindingConfig(
            mode=self.mode,
            max_transfers=self.max_transfers,
            preferred_lines=parse_line_preference(self.line_preference),
        )

    # ------------------------------------------------------------- run
    def run(self, argv=None):
        """Entry point. Returns the process exit code."""
        self.parse_arguments(argv)

        if self.check_data:
            return self.run_data_check()

        try:
            self.manager = DataManager()
        except Exception as exc:  # data loading errors must not crash the program
            print(f"Error: could not load subway data: {exc}")
            return 1

        try:
            self.config = self.build_config()
        except ValueError as exc:
            print(f"Error: invalid settings: {exc}")
            return 2

        if self.manager.load_warnings:
            print(f"Warning: {len(self.manager.load_warnings)} problem(s) found while loading data "
                  "(run with --check_data for details).")

        print("Beijing Subway Fare Calculation System")
        self.print_help()
        return self.interactive_loop()

    def run_data_check(self):
        """Run the integrity check, print the report, and return 0 (pass) or 1 (fail)."""
        try:
            manager = DataManager()
        except Exception as exc:
            print(f"Error: could not load subway data: {exc}")
            return 1
        checker = DataIntegrityChecker(manager)
        checker.run()
        print(checker.report())
        return 0 if checker.last_check_passed else 1

    def print_help(self):
        """Print usage hints for the interactive prompt."""
        print("Enter a query as 'Starting Station; Ending Station'.")
        print("Commands: help | mode <shortest_distance|least_transfer|comprehensive> | "
              "transfers <n|none> | quit")

    def interactive_loop(self):
        """Read and process queries until the user quits."""
        while True:
            try:
                raw = input("\nQuery> ")
            except (EOFError, KeyboardInterrupt):
                print()
                return 0
            text = raw.strip()
            if not text:
                continue
            lowered = text.lower()
            if lowered in EXIT_COMMANDS:
                return 0
            if lowered == "help":
                self.print_help()
                continue
            parts = text.split()
            if parts[0].lower() == "mode":
                self._command_mode(parts[1:])
                continue
            if parts[0].lower() == "transfers":
                self._command_transfers(parts[1:])
                continue
            self.process_query(text)

    def _command_mode(self, args):
        if len(args) != 1 or args[0] not in VALID_MODES:
            print(f"Usage: mode <{'|'.join(VALID_MODES)}>")
            return
        previous = self.mode
        self.mode = args[0]
        try:
            self.config = self.build_config()
        except ValueError as exc:
            self.mode = previous
            print(f"Error: {exc}")
            return
        print(f"Query mode set to {self.mode}")

    def _command_transfers(self, args):
        if len(args) != 1 or (args[0] != "none" and not args[0].isdigit()):
            print("Usage: transfers <n|none>")
            return
        previous = self.max_transfers
        self.max_transfers = None if args[0] == "none" else int(args[0])
        try:
            self.config = self.build_config()
        except ValueError as exc:
            self.max_transfers = previous
            print(f"Error: {exc}")
            return
        print(f"Max transfers set to {'unlimited' if self.max_transfers is None else self.max_transfers}")

    # ----------------------------------------------------------- query
    def process_query(self, text):
        """Validate, compute, render and optionally export one query.

        Returns:
            bool: True if a result was produced.
        """
        try:
            start_raw, end_raw = parse_query(text)
        except InputFormatError as exc:
            print(f"Error: {exc}")
            return False

        try:
            start = self.manager.require_station(start_raw)
        except StationNotFoundError as exc:
            print(f"Error: Starting station '{start_raw}' does not exist, please check the station name")
            self._print_suggestions(exc.suggestions)
            return False
        try:
            end = self.manager.require_station(end_raw)
        except StationNotFoundError as exc:
            print(f"Error: Ending station '{end_raw}' does not exist, please check the station name")
            self._print_suggestions(exc.suggestions)
            return False

        if start != end:
            pass
        else:
            print("Error: Starting station cannot be the same as the ending station")
            return False
        if start != start_raw.strip() or end != end_raw.strip():
            print(f"Standardized station names: '{start}' -> '{end}'")

        try:
            config = self.build_config()
        except ValueError as exc:
            print(f"Error: invalid settings: {exc}")
            return False

        try:
            route = compute_route(
                self.manager.graph,
                self.manager.graph.number_of(start),
                self.manager.graph.number_of(end),
                config,
            )
        except PathNotFoundError as exc:
            print(f"Error: {exc}")
            return False
        except Exception as exc:
            print(f"Error: path calculation failed: {exc}")
            return False

        try:
            summary = summarize_route(route)
        except Exception as exc:
            print(f"Error: fare calculation failed: {exc}")
            return False

        query = {
            "start": start,
            "end": end,
            "mode": self.mode,
            "max_transfers": self.max_transfers,
            "line_preference": parse_line_preference(self.line_preference),
        }
        try:
            report = format_report(query, route, summary, self.format)
        except Exception as exc:
            print(f"Error: report generation failed: {exc}")
            return False

        print(report.content)

        if self.output_file:
            try:
                export_report(report, self.output_file)
                print(f"Result appended to {self.output_file}")
            except OSError as exc:
                print(f"Error: could not write output file: {exc}")
        return True

    @staticmethod
    def _print_suggestions(suggestions):
        if suggestions:
            print(f"Did you mean: {', '.join(suggestions)}?")


def main(argv=None):
    """Run the CLI and return the exit code."""
    return CLI().run(argv)
