"""Command-line interface: argument parsing, input validation and the query loop."""

from __future__ import annotations

import argparse
import sys
from typing import Callable, Optional, TextIO

from src.data_loader import DataLoadError
from src.models import Query
from src.network import SubwayNetwork
from src.pathfinding import VALID_MODES, MODE_SHORTEST_DISTANCE, PathfindingConfig
from src.report import export_report, render_report
from src.route_service import RouteError, compute_route

FORMAT_ERROR_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_COMMANDS = ("q", "quit", "exit")
PROMPT = "Enter 'Starting Station; Ending Station' (or 'quit' to exit): "


class InputFormatError(ValueError):
    """Raised when the query line does not follow the 'A; B' format."""


def parse_query_input(raw: str) -> tuple[str, str]:
    """Split a 'Starting Station; Ending Station' line into two names.

    Raises:
        InputFormatError: If the separator count or the names are invalid.
    """
    if raw.count(";") != 1:
        raise InputFormatError(FORMAT_ERROR_MESSAGE)
    start, end = (part.strip() for part in raw.split(";"))
    if not start or not end:
        raise InputFormatError(FORMAT_ERROR_MESSAGE)
    return start, end


def parse_line_preference(text: Optional[str]) -> list[str]:
    """Parse a comma-separated list of preferred lines."""
    if not text:
        return []
    return [part.strip() for part in text.split(",") if part.strip()]


def _non_negative_int(text: str) -> int:
    """argparse type helper for non-negative integers."""
    try:
        value = int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer: '{text}'") from exc
    if value < 0:
        raise argparse.ArgumentTypeError("value must be non-negative")
    return value


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway route and fare calculator (CLI).",
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", dest="format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), e.g. 'Line 1' (comma-separated for several)")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


class SubwayCLI:
    """Interactive query loop supporting repeated queries in one session."""

    def __init__(self, args: argparse.Namespace, network: SubwayNetwork,
                 input_func: Optional[Callable[[str], str]] = None,
                 out_stream: Optional[TextIO] = None) -> None:
        self.args = args
        self.network = network
        self._input = input_func or input
        self._out = out_stream or sys.stdout
        preferred = parse_line_preference(getattr(args, "line_preference", None))
        for line in preferred:
            if line not in self.network.lines:
                self._print(f"Warning: line preference '{line}' is not a known line; it will have no effect")
        self.config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )

    def _print(self, text: str = "") -> None:
        self._out.write(text + "\n")
        self._out.flush()

    def _error(self, text: str) -> None:
        self._print(f"Error: {text}")

    def process_query(self, raw: str) -> bool:
        """Validate and answer one query line.

        Returns:
            True if the query produced a report, False otherwise.
        """
        try:
            start_raw, end_raw = parse_query_input(raw)
        except InputFormatError as exc:
            self._error(str(exc))
            return False

        start = self.network.standardize_station_name(start_raw)
        if start is None:
            self._error(f"Starting station '{start_raw}' does not exist, please check the station name")
            return False
        end = self.network.standardize_station_name(end_raw)
        if end is None:
            self._error(f"Ending station '{end_raw}' does not exist, please check the station name")
            return False
        if start == end:
            self._error("Starting station cannot be the same as the ending station")
            return False

        try:
            route = compute_route(self.network, start, end, self.config)
        except RouteError as exc:
            self._error(str(exc))
            return False

        query = Query(
            start_station=start,
            end_station=end,
            mode=self.config.mode,
            max_transfers=self.config.max_transfers,
            line_preference=",".join(self.config.preferred_lines) or None,
        )
        fmt = getattr(self.args, "format", "text")
        try:
            content = render_report(query, route, fmt)
        except Exception as exc:
            self._error(f"Report generation failed: {exc}")
            return False
        self._print(content)

        output_file = getattr(self.args, "output_file", None)
        if output_file:
            try:
                export_report(query, route, fmt, output_file)
                self._print(f"Result appended to {output_file}")
            except OSError as exc:
                self._error(f"Cannot write output file '{output_file}': {exc}")
                return False
        return True

    def run(self) -> int:
        """Run the continuous query loop until the user quits or input ends."""
        self._print("Beijing Subway Fare Calculation System")
        self._print("Example: 西直门; 国贸")
        while True:
            try:
                raw = self._input(PROMPT)
            except EOFError:
                self._print("")
                return 0
            except KeyboardInterrupt:
                self._print("")
                return 0
            raw = raw.strip()
            if not raw:
                continue
            if raw.lower() in EXIT_COMMANDS:
                return 0
            self.process_query(raw)


def main(argv: Optional[list[str]] = None) -> int:
    """Entry point of the CLI. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        network = SubwayNetwork()
    except DataLoadError as exc:
        print(f"Error: {exc}")
        return 1

    if args.check_data:
        report = network.check_integrity()
        for line in report.to_lines():
            print(line)
        return 0 if report.is_ok else 1

    cli = SubwayCLI(args, network)
    return cli.run()
