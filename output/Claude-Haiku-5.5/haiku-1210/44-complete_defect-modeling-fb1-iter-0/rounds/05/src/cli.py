"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import difflib
import json
import sys
from dataclasses import dataclass
from typing import Callable, Optional

from src.data_loader import DataManager
from src.models import PathQuery, Route
from src.pathfinding import (
    MODE_SHORTEST_DISTANCE,
    VALID_MODES,
    PathfindingConfig,
    ShortestPath,
    build_route,
)
from src.report import PathReport, build_report, summarize_route

SEPARATOR = ";"
FORMAT_CHOICES = ("text", "json")
EXIT_COMMANDS = ("exit", "quit", "q")
FORMAT_ERROR_MESSAGE = ("Input format incorrect, please use "
                        "'Starting Station; Ending Station' format")
PROMPT = "Enter 'Starting Station; Ending Station' (or 'exit' to quit): "


@dataclass
class CommandLineOptions:
    """Parsed command-line arguments."""

    output_file: Optional[str] = None
    format: str = "text"
    mode: str = MODE_SHORTEST_DISTANCE
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None
    check_data: bool = False


class InputFormatError(ValueError):
    """Raised when the query text does not follow the required format."""


class StationNotFoundError(ValueError):
    """Raised when a station name cannot be matched to an official station."""


def parse_arguments(argv=None) -> CommandLineOptions:
    """Parse command-line arguments into CommandLineOptions."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI)."
    )
    parser.add_argument("--output_file", default=None,
                        help="Write the latest query result to this file.")
    parser.add_argument("--format", choices=FORMAT_CHOICES, default="text",
                        help="Output format: text or json (default: text).")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="Path query mode (default: shortest_distance).")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of transfers allowed.")
    parser.add_argument("--line_preference", default=None,
                        help='Preferred line, e.g. "Line 1".')
    parser.add_argument("--check_data", action="store_true",
                        help="Run the data integrity check and exit.")
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    preference = args.line_preference.strip() if args.line_preference else None
    return CommandLineOptions(
        output_file=args.output_file,
        format=args.format,
        mode=args.mode,
        max_transfers=args.max_transfers,
        line_preference=preference or None,
        check_data=args.check_data,
    )


class InputValidator:
    """Validates and standardizes 'Starting Station; Ending Station' input."""

    def __init__(self, station_names, separator: str = SEPARATOR) -> None:
        self.separator = separator
        self._names = list(station_names)
        self._lookup = {self.normalize(name): name for name in self._names}

    @staticmethod
    def normalize(name: str) -> str:
        """Normalize whitespace and case for station name matching."""
        return " ".join(str(name).split()).casefold()

    def parse(self, text: str) -> tuple:
        """Split the input text into raw starting and ending station names."""
        if text is None or text.count(self.separator) != 1:
            raise InputFormatError(FORMAT_ERROR_MESSAGE)
        start, end = (part.strip() for part in text.split(self.separator))
        if not start or not end:
            raise InputFormatError(FORMAT_ERROR_MESSAGE)
        return start, end

    def standardize_station(self, raw_name: str, role: str) -> str:
        """Map a user-supplied name onto the official station name."""
        key = self.normalize(raw_name)
        if key in self._lookup:
            return self._lookup[key]
        message = f"{role} station '{raw_name}' does not exist, please check the station name"
        suggestions = difflib.get_close_matches(raw_name, self._names, n=3, cutoff=0.6)
        if suggestions:
            message += f" (did you mean: {', '.join(suggestions)}?)"
        raise StationNotFoundError(message)

    def validate(self, text: str) -> tuple:
        """Full validation: format, station existence and logical rules."""
        start_raw, end_raw = self.parse(text)
        start = self.standardize_station(start_raw, "Starting")
        end = self.standardize_station(end_raw, "Ending")
        if start == end:
            raise ValueError("Starting station cannot be the same as the ending station")
        return start, end


class CommandLineInterface:
    """Interactive, continuous query loop."""

    def __init__(self, options: CommandLineOptions, data_manager: DataManager = None,
                 input_func: Callable = input, output_func: Callable = print) -> None:
        self.options = options
        self.data_manager = data_manager or DataManager()
        self._input = input_func
        self._output = output_func
        self.running = False
        self.validator: Optional[InputValidator] = None

    def run(self) -> int:
        """Run the program: integrity check, or the interactive query loop."""
        if self.options.check_data:
            return self.run_integrity_check()

        graph = self.data_manager.get_graph()
        self.validator = InputValidator(graph.station_to_number.keys())
        self._warn_on_unknown_preference()
        self._print_banner()

        self.running = True
        try:
            while self.running:
                try:
                    raw = self._input(PROMPT)
                except (EOFError, KeyboardInterrupt):
                    self._output("")
                    break
                text = raw.strip()
                if not text:
                    continue
                if text.lower() in EXIT_COMMANDS:
                    break
                self.process_query(text)
        finally:
            self.running = False
        self._output("Goodbye.")
        return 0

    def run_integrity_check(self) -> int:
        """Execute the data integrity check and return an exit code."""
        passed = self.data_manager.check_integrity()
        self._output(self.data_manager.integrity_report())
        return 0 if passed else 1

    def process_query(self, text: str) -> Optional[PathReport]:
        """Handle one query. Returns the report, or None on any error."""
        try:
            start, end = self.validator.validate(text)
        except ValueError as exc:
            self._output(f"Error: {exc}")
            return None

        query = PathQuery(
            start_station=start,
            end_station=end,
            mode=self.options.mode,
            max_transfers=self.options.max_transfers,
            line_preference=self.options.line_preference,
        )

        try:
            route = self.compute_route(query)
        except (KeyError, ValueError, IndexError) as exc:
            self._output(f"Path calculation error: {exc}")
            return None
        if route is None:
            self._output(f"No path found from '{start}' to '{end}' under the current "
                         f"constraints (mode={query.mode}, "
                         f"max_transfers={query.max_transfers}).")
            return None

        try:
            summary = summarize_route(route)
            report = build_report(self.options.format, query, route, summary)
        except (TypeError, ValueError, ArithmeticError) as exc:
            self._output(f"Fare calculation error: {exc}")
            return None

        self._output(report.content)
        if self.options.output_file:
            self._write_report(report)
        return report

    def compute_route(self, query: PathQuery) -> Optional[Route]:
        """Run the shortest-path search for a query."""
        graph = self.data_manager.get_graph()
        source = graph.station_number(query.start_station)
        target = graph.station_number(query.end_station)
        preferred = [query.line_preference] if query.line_preference else []
        config = PathfindingConfig(mode=query.mode, max_transfers=query.max_transfers,
                                   preferred_lines=preferred)
        shortest = ShortestPath(graph, source, config)
        if target not in shortest.dist_to:
            return None
        return build_route(graph, shortest, target)

    def _write_report(self, report: PathReport) -> None:
        path = self.options.output_file
        try:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(report.content + "\n")
            report.output_file = path
            self._output(f"Result written to {path}")
        except OSError as exc:
            self._output(f"Could not write output file '{path}': {exc}")

    def _warn_on_unknown_preference(self) -> None:
        preference = self.options.line_preference
        if preference and preference not in self.data_manager.line_names():
            self._output(f"Warning: line '{preference}' is not found in the data; "
                         f"line preference will have no effect.")

    def _print_banner(self) -> None:
        self._output("Beijing Subway Fare Calculation System")
        self._output(f"Mode: {self.options.mode} | Format: {self.options.format} | "
                     f"Max transfers: "
                     f"{'unlimited' if self.options.max_transfers is None else self.options.max_transfers}")
        self._output("Type 'exit' to quit.")


def main(argv=None) -> int:
    """Program entry point. Returns a process exit code."""
    options = parse_arguments(argv)
    manager = DataManager()
    try:
        manager.load()
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(f"Failed to load subway data: {exc}", file=sys.stderr)
        return 1
    cli = CommandLineInterface(options, manager)
    return cli.run()
