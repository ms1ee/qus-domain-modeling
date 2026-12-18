"""Command-line interface: argument parsing, input validation and continuous queries."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Optional

from data_manager import DataManager
from errors import (
    DataError,
    InputFormatError,
    SameStationError,
    StationNotFoundError,
    SubwayError,
)
from models import Query
from path_service import PathService
from pathfinding import PathfindingConfig
from reporting import ReportGenerator

# Accepted separators between starting and ending station (semicolon is canonical).
SEPARATOR_PATTERN = re.compile(r"[;；,，]")
EXIT_COMMANDS = {"quit", "exit", "q"}

HELP_TEXT = """Commands:
  Enter 'Starting Station; Ending Station' to query a route, e.g. 'Xizhimen; Dongzhimen'
  help  - show this help
  quit  - leave the program"""


class CLI:
    """Interactive command-line session.

    Attributes:
        continuous_mode: When True the session keeps accepting queries until quit.
        input_separator: Canonical separator shown to users.
    """

    def __init__(
        self,
        args: argparse.Namespace,
        manager: DataManager,
        config: PathfindingConfig,
        input_func=input,
        output=sys.stdout,
    ) -> None:
        self.args = args
        self.manager = manager
        self.config = config
        self.service = PathService(manager)
        self.reporter = ReportGenerator(args.output_format)
        self.continuous_mode = True
        self.input_separator = ";"
        self._input = input_func
        self._out = output
        self._file_started = False

    def print(self, text: str = "") -> None:
        print(text, file=self._out)

    def run(self) -> int:
        """Run the query loop until the user quits or input ends."""
        self.print("Beijing Subway Fare Calculation System")
        self.print("Enter 'Starting Station; Ending Station' (type 'help' for help, 'quit' to exit).")
        while True:
            try:
                text = self._input("Query> ")
            except (EOFError, KeyboardInterrupt):
                self.print()
                break
            stripped = text.strip()
            if not stripped:
                continue
            lowered = stripped.lower()
            if lowered in EXIT_COMMANDS:
                break
            if lowered == "help":
                self.print(HELP_TEXT)
                continue
            self.handle_query(stripped)
            if not self.continuous_mode:
                break
        return 0

    def handle_query(self, text: str) -> bool:
        """Validate and execute one query. Returns True on success."""
        try:
            start_raw, end_raw = parse_query_input(text)
            start = resolve_station(self.manager, start_raw, "Starting")
            end = resolve_station(self.manager, end_raw, "Ending")
            if start == end:
                raise SameStationError("Starting station cannot be the same as the ending station")
            query = Query(
                start_station=start,
                end_station=end,
                mode=self.config.mode,
                max_transfers=self.config.max_transfers,
                line_preference=", ".join(self.config.preferred_lines) if self.config.preferred_lines else None,
                output_format=self.reporter.format,
                output_file=self.args.output_file,
            )
            path = self.service.find_path(start, end, self.config)
            report = self.reporter.generate(path, query)
            self.print(report)
            if self.args.output_file:
                self._write_output(report)
            return True
        except SubwayError as exc:
            self.print(f"Error: {exc}")
        except OSError as exc:
            self.print(f"Error: could not write output file: {exc}")
        except Exception as exc:  # last-resort guard keeps the session alive
            self.print(f"Unexpected error: {exc}")
        return False

    def _write_output(self, report: str) -> None:
        mode = "a" if self._file_started else "w"
        with open(self.args.output_file, mode, encoding="utf-8") as handle:
            handle.write(report + "\n")
        self._file_started = True


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare and route calculation system.",
    )
    parser.add_argument("--output_file", default=None, help="write query results to this file")
    parser.add_argument(
        "--format",
        dest="output_format",
        choices=("text", "json"),
        default="text",
        help="output format (default: text)",
    )
    parser.add_argument(
        "--mode",
        choices=PathfindingConfig.VALID_MODES,
        default="shortest_distance",
        help="path query mode (default: shortest_distance)",
    )
    parser.add_argument("--max_transfers", type=int, default=None, help="maximum number of transfers")
    parser.add_argument("--line_preference", default=None, help="preferred line, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true", help="run data integrity check and exit")
    args = parser.parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")
    return args


def parse_query_input(text: str) -> tuple[str, str]:
    """Split 'Starting Station; Ending Station' into two non-empty names.

    Raises:
        InputFormatError: If the text does not contain exactly two station names.
    """
    parts = [part.strip() for part in SEPARATOR_PATTERN.split(text)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise InputFormatError(
            "Input format incorrect, please use 'Starting Station; Ending Station' format"
        )
    return parts[0], parts[1]


def resolve_station(manager: DataManager, raw: str, role: str) -> str:
    """Standardize a user-supplied station name and verify that it exists."""
    official = manager.standardize_station(raw)
    if official is None:
        raise StationNotFoundError(
            f"{role} station '{raw}' does not exist, please check the station name"
        )
    return official


def _resolve_preferences(manager: DataManager, raw: Optional[str]) -> list[str]:
    """Convert the --line_preference argument into canonical line names."""
    if not raw:
        return []
    resolved: list[str] = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        official = manager.standardize_line(part)
        if official is None:
            print(f"Warning: line '{part}' is not in the network and will be ignored", file=sys.stderr)
        elif official not in resolved:
            resolved.append(official)
    return resolved


def main(argv: Optional[list[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    args = parse_args(argv)
    manager = DataManager()

    if args.check_data:
        try:
            manager.load(build_graph=False)
        except (OSError, ValueError, SubwayError) as exc:
            print(f"Error: could not load subway data: {exc}")
            return 1
        ok, messages = manager.check_integrity()
        for message in messages:
            print(message)
        print("Data integrity check PASSED" if ok else "Data integrity check FAILED")
        return 0 if ok else 2

    try:
        manager.load()
    except (OSError, ValueError, json.JSONDecodeError, SubwayError) as exc:
        print(f"Error: could not load subway data: {exc}")
        return 1

    try:
        preferred = _resolve_preferences(manager, args.line_preference)
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1

    session = CLI(args, manager, config)
    return session.run()


if __name__ == "__main__":
    sys.exit(main())
