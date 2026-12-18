"""Command-line interface for the Beijing Subway fare calculation system.

Runs an interactive loop where the user enters "Starting Station; Ending
Station" queries. Command-line options control output format, output file,
query mode, transfer limit, line preference and data checking.
"""

import argparse
import sys
from dataclasses import dataclass
from typing import Optional

from data_integrity import DataIntegrityChecker
from data_loader import DATA_FILE_PATH
from data_manager import DataManager
from fare_calculator import Sum_money
from path_report import FORMAT_JSON, FORMAT_TEXT, SUPPORTED_FORMATS, build_report, write_report
from pathfinding import (
    MODE_SHORTEST_DISTANCE,
    VALID_MODES,
    PathfindingConfig,
    PathNotFoundError,
    find_route,
)

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
INPUT_PROMPT = "Enter 'Starting Station; Ending Station' (or 'quit' to exit): "
EXIT_COMMANDS = ("quit", "exit", "q")


class QueryError(Exception):
    """A user-facing error raised while answering a query."""


@dataclass
class CommandLineArguments:
    """Parsed command-line options."""

    output_file: Optional[str] = None
    format: str = FORMAT_TEXT
    mode: str = MODE_SHORTEST_DISTANCE
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None
    check_data: bool = False


def parse_query_input(text):
    """Split a "Starting Station; Ending Station" string.

    Both the ASCII semicolon and the full-width Chinese semicolon are accepted.

    Returns:
        A tuple ``(start, end)`` of stripped, non-empty strings.

    Raises:
        QueryError: If the input does not contain exactly two non-empty parts.
    """
    if text is None or not text.strip():
        raise QueryError(INPUT_FORMAT_MESSAGE)
    parts = text.replace("\uff1b", ";").split(";")
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise QueryError(INPUT_FORMAT_MESSAGE)
    return parts[0].strip(), parts[1].strip()


def _non_negative_int(value) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"'{value}' is not an integer") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value must be non-negative")
    return number


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation system (interactive CLI).",
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="Write each query result to this file (overwritten per query).",
    )
    parser.add_argument(
        "--format",
        choices=SUPPORTED_FORMATS,
        default=FORMAT_TEXT,
        help="Output format: text or json (default: text).",
    )
    parser.add_argument(
        "--mode",
        choices=VALID_MODES,
        default=MODE_SHORTEST_DISTANCE,
        help="Path query mode (default: shortest_distance).",
    )
    parser.add_argument(
        "--max_transfers",
        type=_non_negative_int,
        default=None,
        help="Maximum number of allowed transfers (default: no limit).",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help="Preferred line name, e.g. 'Line 1' (used as a tie-breaker).",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="Run the data integrity check and exit.",
    )
    return parser


def parse_arguments(argv=None) -> CommandLineArguments:
    """Parse ``argv`` (or ``sys.argv``) into ``CommandLineArguments``."""
    namespace = build_arg_parser().parse_args(argv)
    return CommandLineArguments(
        output_file=namespace.output_file,
        format=namespace.format,
        mode=namespace.mode,
        max_transfers=namespace.max_transfers,
        line_preference=namespace.line_preference,
        check_data=namespace.check_data,
    )


class SubwayCLI:
    """Interactive query session.

    Args:
        arguments: The parsed ``CommandLineArguments``.
        data_manager: The ``DataManager`` providing the network.
        input_func: Function used to read user input (for testing/injection).
    """

    def __init__(self, arguments, data_manager, input_func=input):
        self.arguments = arguments
        self.data_manager = data_manager
        self.input_func = input_func
        preferred = [arguments.line_preference] if arguments.line_preference else []
        self.config = PathfindingConfig(
            mode=arguments.mode,
            max_transfers=arguments.max_transfers,
            preferred_lines=preferred,
        )

    def answer_query(self, text):
        """Validate the input, compute the route and fare, and build a report.

        Raises:
            QueryError: For any user-facing problem (format, unknown station,
                same station, no path, fare error).
        """
        start_raw, end_raw = parse_query_input(text)
        network = self.data_manager.network

        start = network.resolve_station_name(start_raw)
        if start is None:
            raise QueryError(f"Starting station '{start_raw}' does not exist, please check the station name")
        end = network.resolve_station_name(end_raw)
        if end is None:
            raise QueryError(f"Ending station '{end_raw}' does not exist, please check the station name")
        if start == end:
            raise QueryError("Starting station cannot be the same as the ending station")

        try:
            path = find_route(network, start, end, self.config)
        except PathNotFoundError as exc:
            raise QueryError(f"Path calculation failed: {exc}") from exc
        except (ValueError, KeyError) as exc:
            raise QueryError(f"Path calculation error: {exc}") from exc

        try:
            fare = Sum_money(path.total_distance_meters)
        except (TypeError, ValueError) as exc:
            raise QueryError(f"Fare calculation error: {exc}") from exc

        return build_report(path, start, end, self.arguments.mode, self.arguments.format, fare)

    def run(self) -> int:
        """Run the interactive loop until the user quits. Returns exit code."""
        network = self.data_manager.network
        print("Beijing Subway fare calculation system")
        print(f"Mode: {self.arguments.mode}, format: {self.arguments.format}")
        if self.arguments.line_preference and self.arguments.line_preference not in network.lines:
            print(f"Warning: line preference '{self.arguments.line_preference}' is not a known line")
        if self.arguments.output_file and self.arguments.format == FORMAT_JSON:
            print("Results will be written to the output file in JSON format.")

        while True:
            try:
                raw = self.input_func(INPUT_PROMPT)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            text = raw.strip()
            if not text:
                continue
            if text.lower() in EXIT_COMMANDS:
                break
            try:
                report = self.answer_query(text)
            except QueryError as exc:
                print(f"Error: {exc}")
                continue
            except Exception as exc:  # defensive: keep the session alive
                print(f"Unexpected error while processing the query: {exc}")
                continue

            print(report.content)
            if self.arguments.output_file:
                try:
                    write_report(report, self.arguments.output_file)
                    print(f"Result written to {self.arguments.output_file}")
                except OSError as exc:
                    print(f"Could not write output file: {exc}")
        print("Goodbye.")
        return 0


def main(argv=None) -> int:
    """Program entry point. Returns the process exit code."""
    arguments = parse_arguments(argv)
    try:
        manager = DataManager()
    except (OSError, ValueError) as exc:
        print(f"Failed to load subway data from {DATA_FILE_PATH}: {exc}", file=sys.stderr)
        return 1

    if arguments.check_data:
        checker = DataIntegrityChecker()
        passed = checker.run(manager.network)
        print(checker.report)
        return 0 if passed else 1

    return SubwayCLI(arguments, manager).run()
