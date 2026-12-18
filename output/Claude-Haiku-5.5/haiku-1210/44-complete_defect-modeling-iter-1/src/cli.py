"""Command-line interface: argument parsing, input validation and query loop."""
from __future__ import annotations

import argparse
import os
import sys
from typing import Callable, Optional, TextIO

from data_manager import DataManager
from fare_calculator import Sum_money
from models import Query
from path_report import build_report
from pathfinding import (
    VALID_MODES,
    MODE_SHORTEST_DISTANCE,
    PathfindingConfig,
    PathNotFoundError,
    find_route,
)

INPUT_FORMAT_HINT = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_COMMANDS = ("q", "quit", "exit")


class InputFormatError(ValueError):
    """The query text does not follow the 'Start; End' format."""


class StationNameError(ValueError):
    """A station name is not an official station."""


class LogicError(ValueError):
    """The query is logically invalid (e.g. identical start and end)."""


def _non_negative_int(value: str) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("must not be negative")
    return number


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI)."
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="Write the most recent query result to this file.",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format: text (default) or json.",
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
        help="Maximum number of transfers allowed.",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help="Preferred line name, e.g. 'Line 1'.",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="Run the data integrity check and exit.",
    )
    return parser.parse_args(argv)


def parse_query_text(text: str) -> tuple[str, str]:
    """Split 'Starting Station; Ending Station' into its two parts.

    Raises:
        InputFormatError: If the text does not contain exactly one semicolon
            separating two non-empty names.
    """
    parts = text.split(";")
    if len(parts) != 2:
        raise InputFormatError(INPUT_FORMAT_HINT)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(INPUT_FORMAT_HINT)
    return start, end


def run_data_check(data_manager: DataManager, out: TextIO = sys.stdout) -> int:
    """Run the integrity check, print the results and return an exit code."""
    errors, warnings = data_manager.check_integrity()
    print("Data integrity check", file=out)
    print(f"  Stations: {len(data_manager.station_names())}", file=out)
    print(f"  Lines: {len(data_manager.line_names())}", file=out)
    print(f"  Connections (graph edges): {data_manager.graph.edge_count}", file=out)
    print(f"  Errors: {len(errors)}", file=out)
    for message in errors:
        print(f"    [ERROR] {message}", file=out)
    print(f"  Warnings: {len(warnings)}", file=out)
    for message in warnings:
        print(f"    [WARN] {message}", file=out)
    if errors:
        print("Result: FAILED", file=out)
        return 1
    print("Result: PASSED", file=out)
    return 0


class SubwayCLI:
    """Interactive query loop supporting continuous queries."""

    def __init__(
        self,
        data_manager: DataManager,
        args: argparse.Namespace,
        input_func: Callable[[str], str] = input,
        output: Optional[TextIO] = None,
    ) -> None:
        self.data_manager = data_manager
        self.args = args
        self._input = input_func
        self._out = output if output is not None else sys.stdout
        self.running = True
        self.config = self._build_config()

    # ----- helpers -----------------------------------------------------------
    def _print(self, message: str = "") -> None:
        print(message, file=self._out)

    def _build_config(self) -> PathfindingConfig:
        preferred: list[str] = []
        preference = (self.args.line_preference or "").strip()
        if preference:
            if preference in self.data_manager.line_names():
                preferred = [preference]
            else:
                self._print(
                    f"Warning: line preference '{preference}' is not a known line; ignoring it."
                )
        return PathfindingConfig(
            mode=self.args.mode,
            max_transfers=self.args.max_transfers,
            preferred_lines=preferred,
        )

    def validate_query(self, text: str) -> tuple[str, str]:
        """Validate the query text and return official station names.

        Raises:
            InputFormatError, StationNameError, LogicError
        """
        raw_start, raw_end = parse_query_text(text)
        start = self.data_manager.standardize_station_name(raw_start)
        if start is None:
            raise StationNameError(
                f"Starting station '{raw_start}' does not exist, please check the station name"
            )
        end = self.data_manager.standardize_station_name(raw_end)
        if end is None:
            raise StationNameError(
                f"Ending station '{raw_end}' does not exist, please check the station name"
            )
        if start == end:
            raise LogicError("Starting station cannot be the same as the ending station")
        return start, end

    def _write_output_file(self, content: str) -> None:
        path = self.args.output_file
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content + "\n")
        self._print(f"Result saved to {path}")

    # ----- query handling ----------------------------------------------------
    def handle_query(self, text: str) -> bool:
        """Process one query. Returns True on success."""
        try:
            start, end = self.validate_query(text)
        except (InputFormatError, StationNameError, LogicError) as exc:
            self._print(f"Error: {exc}")
            return False

        try:
            route = find_route(self.data_manager, start, end, self.config)
        except PathNotFoundError as exc:
            self._print(f"Error: {exc}")
            return False
        except Exception as exc:  # defensive: path calculation failure
            self._print(f"Error: path calculation failed: {exc}")
            return False

        try:
            fare = Sum_money(route.total_distance_meters)
        except Exception as exc:  # defensive: fare calculation failure
            self._print(f"Error: fare calculation failed: {exc}")
            return False

        query = Query(
            start_station=start,
            end_station=end,
            mode=self.config.mode,
            format=self.args.format,
            output_file=self.args.output_file,
            max_transfers=self.config.max_transfers,
            line_preference=self.config.preferred_lines[0] if self.config.preferred_lines else None,
        )
        try:
            report = build_report(query, route, fare, self.args.format)
        except Exception as exc:  # defensive: report rendering failure
            self._print(f"Error: report generation failed: {exc}")
            return False

        self._print(report.content)
        if self.args.output_file:
            try:
                self._write_output_file(report.content)
            except OSError as exc:
                self._print(f"Error: could not write output file: {exc}")
                return False
        return True

    def run(self) -> None:
        """Run the continuous query loop until the user quits or input ends."""
        self._print("Beijing Subway Fare Calculator")
        self._print("Enter 'Starting Station; Ending Station' to query, or 'q' to quit.")
        while self.running:
            try:
                line = self._input("> ")
            except EOFError:
                self._print("")
                break
            except KeyboardInterrupt:
                self._print("")
                break
            text = line.strip()
            if not text:
                continue
            if text.lower() in EXIT_COMMANDS:
                break
            self.handle_query(text)
        self._print("Goodbye.")
