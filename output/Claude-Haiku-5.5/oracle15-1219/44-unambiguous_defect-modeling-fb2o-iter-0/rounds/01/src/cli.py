"""Command-line interface for the Beijing Subway fare calculation system.

Usage examples:
    python src/cli.py
    python src/cli.py --mode least_transfer --format json
    python src/cli.py --max_transfers 1 --line_preference "Line 1" --output_file result.txt
    python src/cli.py --check_data
"""

import argparse
import os
import re
import sys

from data_loader import DataLoadError
from data_manager import DataManager
from models import PathReport, Query
from pathfinding import VALID_MODES
from reporter import render_report, write_report
from service import NoRouteError, QueryError, run_query

# Accepted separators between the starting and ending station.
SEPARATOR_PATTERN = re.compile(r"[;；,，]")
FORMAT_ERROR_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_COMMANDS = ("quit", "exit", "q")
HELP_COMMANDS = ("help", "?")
HELP_TEXT = (
    "Enter a query in the form 'Starting Station; Ending Station', e.g. '西直门; 国贸'.\n"
    "Commands: help, quit (exit, q)."
)


class InputFormatError(ValueError):
    """Raised when the user input does not follow the expected query format."""


def parse_query_input(text):
    """Split user input into raw ``(start, end)`` station strings.

    Raises:
        InputFormatError: If the input does not contain exactly one separator
            with two non-empty station names.
    """
    parts = SEPARATOR_PATTERN.split(text)
    if len(parts) != 2:
        raise InputFormatError(FORMAT_ERROR_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(FORMAT_ERROR_MESSAGE)
    return start, end


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation and route query tool."
    )
    parser.add_argument("--output_file", default=None,
                        help="Write the query result to this file.")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="Output format (default: text).")
    parser.add_argument("--mode", choices=VALID_MODES, default="shortest_distance",
                        help="Path query mode (default: shortest_distance).")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of allowed transfers.")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line name, e.g. 'Line 1'.")
    parser.add_argument("--check_data", action="store_true",
                        help="Run data integrity checks and exit.")
    return parser


class CommandLineInterface:
    """Interactive query loop supporting continuous queries.

    Attributes:
        network: The SubwayNetwork to query.
        args: Parsed command-line arguments.
        line_preference: Official preferred line name or None.
        continuous_query_enabled: Whether the loop keeps accepting queries.
    """

    def __init__(self, network, args, line_preference=None, input_func=input):
        self.network = network
        self.args = args
        self.line_preference = line_preference
        self.input_func = input_func
        self.continuous_query_enabled = True

    def run(self):
        """Run the interactive loop until the user quits. Returns an exit code."""
        print("Beijing Subway Fare Calculation System")
        print(HELP_TEXT)
        while self.continuous_query_enabled:
            try:
                text = self.input_func("\nEnter query: ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            text = text.strip()
            if not text:
                continue
            lowered = text.lower()
            if lowered in EXIT_COMMANDS:
                break
            if lowered in HELP_COMMANDS:
                print(HELP_TEXT)
                continue
            try:
                start_raw, end_raw = parse_query_input(text)
            except InputFormatError as exc:
                print(f"Error: {exc}")
                continue
            self.handle_query(start_raw, end_raw)
        return 0

    def handle_query(self, start_raw, end_raw):
        """Validate station names, compute the route and print/write the result.

        Returns:
            bool: True if a result was produced.
        """
        start = self.network.resolve_station_name(start_raw)
        if start is None:
            print(f"Error: Starting station '{start_raw}' does not exist, please check the station name")
            self._print_suggestions(start_raw)
            return False
        end = self.network.resolve_station_name(end_raw)
        if end is None:
            print(f"Error: Ending station '{end_raw}' does not exist, please check the station name")
            self._print_suggestions(end_raw)
            return False
        if start == end:
            print("Error: Starting station cannot be the same as the ending station")
            return False

        query = Query(
            start_station=start,
            end_station=end,
            mode=self.args.mode,
            max_transfers=self.args.max_transfers,
            line_preference=self.line_preference,
        )
        try:
            route, summary = run_query(self.network, query)
        except NoRouteError as exc:
            print(f"Error: {exc}")
            return False
        except QueryError as exc:
            print(f"Error: {exc}")
            return False
        except Exception as exc:  # defensive: never crash the interactive loop
            print(f"Error: unexpected failure while calculating the path: {exc}")
            return False

        try:
            report = render_report(query, route, summary, self.args.format)
        except ValueError as exc:
            print(f"Error: {exc}")
            return False
        print(report.content)

        if self.args.output_file:
            try:
                write_report(PathReport(format=report.format, content=report.content,
                                        output_file=self.args.output_file))
                print(f"Result written to {self.args.output_file}")
            except OSError as exc:
                print(f"Error: could not write output file: {exc}")
                return False
        return True

    def _print_suggestions(self, name):
        """Print close station name matches for an unknown station."""
        suggestions = self.network.suggest_stations(name)
        if suggestions:
            print("Did you mean: " + ", ".join(suggestions) + "?")


def main(argv=None):
    """Entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        manager = DataManager()
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = manager.run_integrity_check()
        print(report.to_text())
        return 0 if report.passed else 1

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    line_preference = None
    if args.line_preference:
        line_preference = manager.network.resolve_line_name(args.line_preference)
        if line_preference is None:
            print(f"Error: Line '{args.line_preference}' does not exist", file=sys.stderr)
            return 2

    cli = CommandLineInterface(manager.network, args, line_preference=line_preference)
    return cli.run()


if __name__ == "__main__":
    sys.exit(main())
