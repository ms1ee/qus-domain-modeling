"""Command-line interface for the Beijing Subway fare calculation system."""
import argparse
import re
import sys
from dataclasses import dataclass
from typing import Optional

from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from fare_calculator import FareError
from integrity_checker import DataIntegrityChecker
from path_service import RouteError, plan_route
from pathfinding import (
    DEFAULT_MODE,
    VALID_MODES,
    NoPathError,
    PathfindingConfig,
    PathfindingError,
)
from report import render, write_report
from subway_network import LineNotFoundError, StationNotFoundError, SubwayNetwork

SEPARATOR_PATTERN = re.compile(r"[;；,，]")
LINE_SPLIT_PATTERN = re.compile(r"[,，]")
QUIT_COMMANDS = ("quit", "exit", "q")
HELP_COMMANDS = ("help", "?")
PROMPT = "Query> "
FORMAT_CHOICES = ("text", "json")


class QueryInputError(ValueError):
    """Raised for user input problems (format, unknown station, same station)."""


@dataclass
class CommandLineOptions:
    """Parsed command-line options."""

    output_file: Optional[str] = None
    format: str = "text"
    mode: str = DEFAULT_MODE
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None
    check_data: bool = False


def _non_negative_int(value):
    """argparse type for non-negative integers."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: '{value}'") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("must not be negative")
    return number


def parse_args(argv=None):
    """Parse command-line arguments into CommandLineOptions."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation system (Dijkstra-based route planning).",
    )
    parser.add_argument("--output_file", default=None,
                        help="write the latest query result to this file")
    parser.add_argument("--format", choices=FORMAT_CHOICES, default="text",
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=DEFAULT_MODE,
                        help="path query mode (default: comprehensive)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. 'Line 1' (comma separated for several)")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    args = parser.parse_args(argv)
    return CommandLineOptions(
        output_file=args.output_file,
        format=args.format,
        mode=args.mode,
        max_transfers=args.max_transfers,
        line_preference=args.line_preference,
        check_data=args.check_data,
    )


def parse_query(text):
    """Split 'Starting Station; Ending Station' input into two names.

    Accepts ';', '；', ',' or '，' as separator.

    Raises:
        QueryInputError: if the format is wrong.
    """
    parts = [part.strip() for part in SEPARATOR_PATTERN.split(text)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise QueryInputError(
            "Input format incorrect, please use 'Starting Station; Ending Station' format"
        )
    return parts[0], parts[1]


def parse_line_preference(value, network):
    """Convert the --line_preference value into a list of official line names.

    Raises:
        LineNotFoundError: if a line name is unknown.
    """
    if not value:
        return []
    names = []
    for part in LINE_SPLIT_PATTERN.split(value):
        part = part.strip()
        if part:
            names.append(network.resolve_line(part))
    return names


HELP_TEXT = """Commands:
  <Starting Station>; <Ending Station>   plan a route, e.g. 'Station A; Station B'
  help                                   show this help
  quit / exit / q                        leave the program"""


class SubwayCLI:
    """Interactive query loop supporting continuous queries."""

    def __init__(self, network, options, input_func=input, output=None, error=None):
        self.network = network
        self.options = options
        self._input = input_func
        self._out = output if output is not None else sys.stdout
        self._err = error if error is not None else sys.stderr
        self.last_result = None
        self._config = PathfindingConfig(
            mode=options.mode,
            max_transfers=options.max_transfers,
            preferred_lines=parse_line_preference(options.line_preference, network),
        )

    # ------------------------------------------------------------------
    # Output helpers
    # ------------------------------------------------------------------
    def _print(self, text=""):
        print(text, file=self._out)

    def _error(self, text):
        print(f"Error: {text}", file=self._err)

    # ------------------------------------------------------------------
    # Query handling
    # ------------------------------------------------------------------
    def _resolve(self, label, name):
        """Resolve one station name, producing a labelled error message."""
        try:
            return self.network.resolve_station(name)
        except StationNotFoundError as exc:
            message = f"{label} station '{name}' does not exist, please check the station name"
            if exc.suggestions:
                message += f". Did you mean: {', '.join(exc.suggestions)}?"
            raise QueryInputError(message) from exc

    def handle_query(self, text):
        """Process one 'start; end' query. Returns True on success."""
        try:
            start_raw, end_raw = parse_query(text)
            start = self._resolve("Starting", start_raw)
            end = self._resolve("Ending", end_raw)
            if start == end:
                raise QueryInputError("Starting station cannot be the same as the ending station")
        except QueryInputError as exc:
            self._error(str(exc))
            return False

        try:
            result = plan_route(self.network, start, end, self._config)
        except (NoPathError, PathfindingError) as exc:
            self._error(f"Path calculation failed: {exc}")
            return False
        except RouteError as exc:
            self._error(str(exc))
            return False
        except Exception as exc:  # defensive: unexpected path computation failure
            self._error(f"Path calculation failed unexpectedly: {exc}")
            return False

        try:
            content = render(result, self.options.format)
        except FareError as exc:
            self._error(f"Fare calculation failed: {exc}")
            return False
        except Exception as exc:  # defensive: report rendering failure
            self._error(f"Report generation failed: {exc}")
            return False

        self.last_result = result
        self._print(content)

        if self.options.output_file:
            try:
                write_report(self.options.output_file, content)
                self._print(f"Result written to {self.options.output_file}")
            except OSError as exc:
                self._error(f"Cannot write output file: {exc}")
                return False
        return True

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self):
        """Run the continuous query loop until quit or end of input."""
        self._print("Beijing Subway Fare Calculation System")
        self._print(HELP_TEXT)
        while True:
            try:
                raw = self._input(PROMPT)
            except EOFError:
                self._print("")
                self._print("End of input, exiting.")
                return 0
            except KeyboardInterrupt:
                self._print("")
                self._print("Interrupted, exiting.")
                return 0

            text = (raw or "").strip()
            if not text:
                continue
            lowered = text.casefold()
            if lowered in QUIT_COMMANDS:
                return 0
            if lowered in HELP_COMMANDS:
                self._print(HELP_TEXT)
                continue
            self.handle_query(text)


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    options = parse_args(argv)

    try:
        raw_data = load_subway_data(DATA_FILE_PATH)
        network = SubwayNetwork(raw_data)
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Error: failed to build the subway network: {exc}", file=sys.stderr)
        return 1

    if options.check_data:
        checker = DataIntegrityChecker(network, raw_data)
        passed = checker.run()
        print(checker.report())
        return 0 if passed else 1

    for warning in network.warnings:
        print(f"Warning: {warning}", file=sys.stderr)

    try:
        cli = SubwayCLI(network, options)
    except LineNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    except PathfindingError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    return cli.run()
