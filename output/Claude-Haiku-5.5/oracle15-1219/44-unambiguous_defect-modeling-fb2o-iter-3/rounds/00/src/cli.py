"""Command-line interface of the Beijing Subway fare calculation system.

Usage examples:
    python src/main.py
    python src/main.py --mode least_transfer --format json --output_file out/result.jsonl
    python src/main.py --max_transfers 2 --line_preference "Line 1"
    python src/main.py --check_data
"""

from __future__ import annotations

import argparse
import difflib
import re
import sys
from dataclasses import dataclass
from typing import Callable, Iterable, List, Optional, Sequence, Tuple

from data_loader import DATA_FILE_PATH, DataLoadError
from data_manager import DataError, DataManager
from integrity import DataIntegrityChecker
from models import Graph
from pathfinding import (MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig,
                         PathNotFoundError, ShortestPath)
from reporting import FORMAT_JSON, FORMAT_TEXT, PathReport, build_report, write_report

INPUT_FORMAT_HINT = "Input format incorrect, please use 'Starting Station; Ending Station' format"
SEPARATOR_PATTERN = re.compile(r"[;；，,]")
EXIT_COMMANDS = ("quit", "exit", "q")


class CLIError(Exception):
    """A user-facing error message (never a traceback)."""


@dataclass(frozen=True)
class QueryOptions:
    """Options applied to every query of a session."""

    mode: str = MODE_SHORTEST_DISTANCE
    max_transfers: Optional[int] = None
    preferred_lines: Tuple[str, ...] = ()
    output_format: str = FORMAT_TEXT


class StationResolver:
    """Standardizes user-entered station names to official names."""

    def __init__(self, station_names: Iterable[str]) -> None:
        self._official: List[str] = sorted(station_names)
        self._index = {}
        for name in self._official:
            self._index.setdefault(self.normalize(name), name)

    @staticmethod
    def normalize(name: str) -> str:
        """Normalize a name for matching: lowercase, without spaces, hyphens, underscores, apostrophes."""
        return re.sub(r"[\s\-_']", "", name).lower()

    def resolve(self, raw: str, role: str) -> str:
        """Return the official station name matching ``raw``.

        Args:
            raw: Name entered by the user.
            role: "Starting" or "Ending", used in error messages.

        Raises:
            CLIError: If the name is empty or does not match any station.
        """
        cleaned = raw.strip()
        key = self.normalize(cleaned)
        if not key:
            raise CLIError(f"{role} station name is empty")
        if key in self._index:
            return self._index[key]
        message = f"{role} station '{cleaned}' does not exist, please check the station name"
        suggestions = difflib.get_close_matches(cleaned, self._official, n=3, cutoff=0.6)
        if suggestions:
            message += f" (did you mean: {', '.join(suggestions)}?)"
        raise CLIError(message)


def parse_query(text: str) -> Tuple[str, str]:
    """Split a 'Starting Station; Ending Station' input line.

    Raises:
        CLIError: If the input does not contain exactly two non-empty parts.
    """
    parts = SEPARATOR_PATTERN.split(text)
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise CLIError(INPUT_FORMAT_HINT)
    return parts[0].strip(), parts[1].strip()


def parse_line_preference(value: Optional[str]) -> List[str]:
    """Parse a comma-separated list of preferred lines."""
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def run_query(graph: Graph, resolver: StationResolver, start_raw: str, end_raw: str,
              options: QueryOptions) -> PathReport:
    """Validate input, compute the route, and build the report.

    Raises:
        CLIError: On any validation, path calculation, or fare calculation error.
    """
    start = resolver.resolve(start_raw, "Starting")
    end = resolver.resolve(end_raw, "Ending")
    if start == end:
        raise CLIError("Starting station cannot be the same as the ending station")

    try:
        config = PathfindingConfig(mode=options.mode,
                                   max_transfers=options.max_transfers,
                                   preferred_lines=list(options.preferred_lines))
    except ValueError as exc:
        raise CLIError(str(exc)) from exc

    try:
        searcher = ShortestPath(graph, graph.number_of(start), config)
        numbers, edges = searcher.path_with_edges(graph.number_of(end))
    except PathNotFoundError as exc:
        raise CLIError(f"No route found from '{start}' to '{end}' with the given constraints") from exc
    except (ValueError, KeyError) as exc:
        raise CLIError(f"Path calculation failed: {exc}") from exc

    stations = [graph.name_of(number) for number in numbers]
    query = {
        "start": start,
        "end": end,
        "mode": options.mode,
        "max_transfers": options.max_transfers,
        "line_preference": list(options.preferred_lines),
    }
    try:
        return build_report(query, stations, edges, options.output_format, graph.station_lines)
    except (ValueError, TypeError, ArithmeticError) as exc:
        raise CLIError(f"Fare calculation failed: {exc}") from exc


def run_interactive(graph: Graph, options: QueryOptions, output_file: Optional[str],
                    input_func: Callable[[str], str] = input,
                    output_func: Callable[[str], None] = print) -> int:
    """Run the continuous query loop until the user quits.

    Returns:
        Process exit code (0 on normal termination).
    """
    resolver = StationResolver(graph.station_to_number.keys())
    output_func("Beijing Subway fare calculator")
    output_func("Enter 'Starting Station; Ending Station' to query, or 'quit' to exit.")
    file_started = False

    while True:
        try:
            line = input_func("> ")
        except (EOFError, KeyboardInterrupt):
            output_func("")
            break
        text = line.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break
        try:
            start_raw, end_raw = parse_query(text)
            report = run_query(graph, resolver, start_raw, end_raw, options)
        except CLIError as exc:
            output_func(f"Error: {exc}")
            continue

        output_func(report.content)
        if output_file:
            try:
                write_report(report, output_file, append=file_started)
                file_started = True
                output_func(f"Result written to {output_file}")
            except OSError as exc:
                output_func(f"Error: could not write output file: {exc}")
    return 0


def _non_negative_int(value: str) -> int:
    """argparse type for non-negative integers."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: '{value}'") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value must be non-negative")
    return number


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation system (interactive CLI).")
    parser.add_argument("--output_file", default=None,
                        help="export query results to this file (text, or JSON Lines for json)")
    parser.add_argument("--format", dest="format", choices=(FORMAT_TEXT, FORMAT_JSON),
                        default=FORMAT_TEXT, help="output format (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), comma separated, e.g. \"Line 1\"")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Entry point of the CLI.

    Returns:
        Process exit code.
    """
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        manager = DataManager(DATA_FILE_PATH)
        graph = manager.build_graph()
    except (DataLoadError, DataError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        checker = DataIntegrityChecker(graph, manager.data)
        report = checker.run_all()
        print(report.render())
        return 0 if report.passed else 1

    preferred = parse_line_preference(args.line_preference)
    known_lines = set(manager.line_names())
    unknown = [line for line in preferred if line not in known_lines]
    if unknown:
        print(f"Error: unknown line(s) in --line_preference: {', '.join(unknown)}", file=sys.stderr)
        return 2

    options = QueryOptions(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=tuple(preferred),
        output_format=args.format,
    )
    try:
        return run_interactive(graph, options, args.output_file)
    except KeyboardInterrupt:
        print("")
        return 130
