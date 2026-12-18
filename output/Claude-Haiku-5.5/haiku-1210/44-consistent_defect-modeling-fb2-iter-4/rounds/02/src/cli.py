"""
Command-line interface for the Beijing Subway fare calculation system.

Provides an interactive continuous query loop, input validation, station name
standardisation, command-line options and multi-level error handling.
"""

import argparse
import difflib
import re
import sys

from data_loader import DataManager, SubwayDataError
from fare_calculator import Sum_money
from integrity import IntegrityChecker
from models import Query
from pathfinding import (
    MODE_SHORTEST_DISTANCE,
    NoPathError,
    PathfindingConfig,
    VALID_MODES,
    plan_route,
)
from report import FORMAT_TEXT, SUPPORTED_FORMATS, build_report, build_summary, write_report

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_WORDS = ("quit", "exit", "q")
SEPARATOR_PATTERN = r"[;,\uff1b\uff0c]"


class CLIError(Exception):
    """Base class for user-facing errors."""


class InputFormatError(CLIError):
    """The query text does not follow the 'Start; End' format."""


class StationNotFoundError(CLIError):
    """A station name could not be matched to any known station."""


class LogicError(CLIError):
    """A logically invalid query, e.g. identical start and end stations."""


def normalize_name(text):
    """Collapse whitespace and trim a user-entered name."""
    return " ".join(text.split())


def normalize_line(value, known_lines):
    """
    Map a user-entered line name (e.g. '1' or 'line 1') to an official line name.

    Returns None if no known line matches.
    """
    cleaned = normalize_name(value)
    if cleaned.isdigit():
        cleaned = f"Line {cleaned}"
    for line in known_lines:
        if line.lower() == cleaned.lower():
            return line
    return None


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI).")
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=SUPPORTED_FORMATS, default=FORMAT_TEXT,
                        help="output format: text or json")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity checks and exit")
    args = parser.parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")
    return args


class SubwayQueryCLI:
    """Interactive query session."""

    def __init__(self, manager, mode=MODE_SHORTEST_DISTANCE, output_format=FORMAT_TEXT,
                 output_file=None, max_transfers=None, line_preference=None):
        self.manager = manager
        self.mode = mode
        self.output_format = output_format
        self.output_file = output_file
        self.max_transfers = max_transfers
        self.line_preference = line_preference

    def parse_query_text(self, text):
        """Split 'Start; End' (';' or ',' separator) into two names."""
        parts = re.split(SEPARATOR_PATTERN, text)
        if len(parts) != 2 or not all(part.strip() for part in parts):
            raise InputFormatError(INPUT_FORMAT_MESSAGE)
        return normalize_name(parts[0]), normalize_name(parts[1])

    def resolve_station(self, name, role):
        """
        Standardise a station name against the official names.

        Exact and case/space-insensitive matches are accepted directly; other
        names are matched to the nearest official name when reasonably close.
        """
        names = self.manager.station_names()
        if not name:
            raise StationNotFoundError(
                f"{role} station '{name}' does not exist, please check the station name")
        if self.manager.number_of(name) is not None:
            return name
        compact = {n.lower().replace(" ", ""): n for n in names}
        key = name.lower().replace(" ", "")
        if key in compact:
            return compact[key]
        close = difflib.get_close_matches(name, names, n=1, cutoff=0.6)
        if close:
            print(f"Note: {role.lower()} station '{name}' matched to nearest station '{close[0]}'.")
            return close[0]
        raise StationNotFoundError(
            f"{role} station '{name}' does not exist, please check the station name")

    def build_config(self):
        """Create the pathfinding configuration for the current session."""
        preferred = [self.line_preference] if self.line_preference else []
        return PathfindingConfig(self.mode, self.max_transfers, preferred)

    def execute_query(self, text):
        """Validate, compute and render one query. Returns a Report."""
        start_raw, end_raw = self.parse_query_text(text)
        start = self.resolve_station(start_raw, "Starting")
        end = self.resolve_station(end_raw, "Ending")
        if start == end:
            raise LogicError("Starting station cannot be the same as the ending station")

        try:
            config = self.build_config()
            route = plan_route(self.manager.graph, self.manager.number_to_station,
                               self.manager.number_of(start),
                               self.manager.number_of(end), config)
        except NoPathError as exc:
            raise CLIError(f"No route found from '{start}' to '{end}' with the given "
                           f"constraints ({exc})") from exc
        except (ValueError, KeyError) as exc:
            raise CLIError(f"Path calculation failed: {exc}") from exc

        try:
            fare = Sum_money(route.total_distance_meters)
            summary = build_summary(route, fare)
        except (ValueError, ArithmeticError) as exc:
            raise CLIError(f"Fare calculation failed: {exc}") from exc

        query = Query(start_station=start, end_station=end, mode=self.mode,
                      max_transfers=self.max_transfers,
                      line_preference=self.line_preference)
        try:
            return build_report(query, route, summary, self.output_format)
        except ValueError as exc:
            raise CLIError(f"Report generation failed: {exc}") from exc

    def run(self, input_func=input):
        """Run the continuous query loop until the user quits or input ends."""
        print("Beijing Subway fare calculator.")
        print("Enter 'Starting Station; Ending Station' to query, or 'quit' to exit.")
        while True:
            try:
                raw = input_func("> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            text = raw.strip()
            if not text:
                continue
            if text.lower() in EXIT_WORDS:
                break
            try:
                report = self.execute_query(text)
            except CLIError as exc:
                print(f"Error: {exc}")
                continue
            except Exception as exc:  # last-resort guard keeps the session alive
                print(f"Unexpected error: {exc}")
                continue

            print(report.content)
            print()
            if self.output_file:
                try:
                    write_report(report, self.output_file)
                except OSError as exc:
                    print(f"Error: cannot write output file '{self.output_file}': {exc}")
        return 0


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    args = parse_args(argv)

    manager = DataManager()
    try:
        manager.load()
    except SubwayDataError as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        checker = IntegrityChecker(manager)
        passed = checker.run_all_checks()
        for line in checker.summary_lines():
            print(line)
        return 0 if passed else 1

    if args.line_preference:
        resolved = normalize_line(args.line_preference, manager.line_names())
        if resolved is None:
            print(f"Error: unknown line preference '{args.line_preference}'", file=sys.stderr)
            return 2
        args.line_preference = resolved

    try:
        PathfindingConfig(args.mode, args.max_transfers,
                          [args.line_preference] if args.line_preference else [])
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    session = SubwayQueryCLI(
        manager,
        mode=args.mode,
        output_format=args.format,
        output_file=args.output_file,
        max_transfers=args.max_transfers,
        line_preference=args.line_preference,
    )
    return session.run()


if __name__ == "__main__":
    sys.exit(main())
