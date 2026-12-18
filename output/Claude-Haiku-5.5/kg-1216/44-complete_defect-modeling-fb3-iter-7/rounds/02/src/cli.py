"""Command-line interface: argument parsing, input validation and continuous queries."""

import argparse
import sys
from dataclasses import dataclass
from typing import Optional

from data_integrity import DataIntegrityChecker
from data_loader import DATA_FILE_PATH, load_subway_data
from network import StationNotFoundError, SubwayNetwork, UnknownLineError
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig, PathNotFoundError
from report import SUPPORTED_FORMATS, export_report, generate_report
from route_service import FareCalculationError, InvalidQueryError, plan_route

INPUT_FORMAT_ERROR = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_WORDS = ("quit", "exit", "q")


class InputFormatError(ValueError):
    """Raised when a query line does not follow the 'Start; End' format."""


@dataclass
class CommandLineOptions:
    """Options parsed from the command line."""
    output_file: Optional[str] = None
    format: str = "text"
    mode: str = MODE_SHORTEST_DISTANCE
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None
    check_data: bool = False


def parse_query_text(text):
    """Split 'Starting Station; Ending Station' into two stripped names.

    Both the ASCII semicolon and the full-width semicolon are accepted as separators.

    Raises:
        InputFormatError: If the text does not contain exactly two non-empty parts.
    """
    parts = text.replace("\uff1b", ";").split(";")
    if len(parts) != 2:
        raise InputFormatError(INPUT_FORMAT_ERROR)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(INPUT_FORMAT_ERROR)
    return start, end


class CommandLineInterface:
    """Interactive query loop supporting continuous queries without restarting."""

    def __init__(self, network, options, input_stream=None, output_stream=None):
        self.network = network
        self.options = options
        self.input_stream = input_stream or sys.stdin
        self.output_stream = output_stream or sys.stdout
        self.continuous_mode = True
        preferred = [options.line_preference] if options.line_preference else []
        self.config = PathfindingConfig(
            mode=options.mode,
            max_transfers=options.max_transfers,
            preferred_lines=preferred,
        )

    def _write(self, text):
        self.output_stream.write(text + "\n")
        self.output_stream.flush()

    def _read(self, prompt):
        """Read one line; returns None on end of input."""
        self.output_stream.write(prompt)
        self.output_stream.flush()
        line = self.input_stream.readline()
        if line == "":
            return None
        return line.rstrip("\r\n")

    def run(self):
        """Run the query loop until the user quits or input ends. Returns an exit code."""
        self._write("Beijing Subway Fare Calculation System")
        self._write("Enter a query as 'Starting Station; Ending Station' (or 'quit' to exit).")
        while True:
            raw = self._read("> ")
            if raw is None:
                self._write("")
                return 0
            text = raw.strip()
            if not text:
                continue
            if text.lower() in EXIT_WORDS:
                return 0
            self.handle_query(text)

    def handle_query(self, text):
        """Process one query line. Returns True on success."""
        try:
            start_raw, end_raw = parse_query_text(text)
        except InputFormatError as exc:
            self._write(str(exc))
            return False

        try:
            start = self.network.resolve_station(start_raw)
        except StationNotFoundError:
            self._write(f"Starting station '{start_raw}' does not exist, please check the station name")
            return False
        try:
            end = self.network.resolve_station(end_raw)
        except StationNotFoundError:
            self._write(f"Ending station '{end_raw}' does not exist, please check the station name")
            return False

        if start == end:
            self._write("Starting station cannot be the same as the ending station")
            return False

        try:
            route = plan_route(self.network, start, end, self.config)
        except InvalidQueryError as exc:
            self._write(str(exc))
            return False
        except PathNotFoundError:
            self._write(f"No route found from '{start}' to '{end}' under the current constraints")
            return False
        except FareCalculationError as exc:
            self._write(f"Error: {exc}")
            return False
        except Exception as exc:  # defensive: never crash the continuous loop
            self._write(f"Unexpected error while computing the route: {exc}")
            return False

        try:
            report = generate_report(route, fmt=self.options.format)
        except ValueError as exc:
            self._write(f"Error: {exc}")
            return False

        self._write(report.content)

        if self.options.output_file:
            try:
                export_report(report, self.options.output_file)
                self._write(f"Result exported to {self.options.output_file}")
            except OSError as exc:
                self._write(f"Error: cannot write output file: {exc}")
        return True


def build_parser():
    """Build the argparse parser for the CLI options."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (command-line interface)."
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=SUPPORTED_FORMATS, default="text",
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def main(argv=None):
    """Entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except (OSError, ValueError) as exc:
        print(f"Error: cannot load subway data: {exc}", file=sys.stderr)
        return 1

    network = SubwayNetwork(data)

    if args.check_data:
        checker = DataIntegrityChecker().run(network)
        for line in checker.report_lines():
            print(line)
        return 0 if checker.passed() else 1

    line_preference = None
    if args.line_preference:
        try:
            line_preference = network.resolve_line(args.line_preference)
        except UnknownLineError:
            parser.error(f"unknown line '{args.line_preference}'")

    options = CommandLineOptions(
        output_file=args.output_file,
        format=args.format,
        mode=args.mode,
        max_transfers=args.max_transfers,
        line_preference=line_preference,
        check_data=False,
    )

    try:
        cli = CommandLineInterface(network, options)
        return cli.run()
    except KeyboardInterrupt:
        print()
        return 130
