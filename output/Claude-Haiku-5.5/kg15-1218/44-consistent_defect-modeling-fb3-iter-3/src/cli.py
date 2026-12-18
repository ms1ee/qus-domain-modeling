"""
Command-line interface for the Beijing Subway fare calculation system.

Supports interactive continuous queries in the form
"Starting Station; Ending Station" (comma is also accepted as separator),
station name matching, input validation, and the command-line options
--output_file, --format, --mode, --max_transfers, --line_preference and
--check_data.
"""

import argparse
import difflib
import re
import sys
from typing import List, Optional, Sequence, Tuple

from data_loader import DataLoadError
from data_manager import DataManager
from models import Graph
from pathfinding import VALID_MODES, NoPathError, PathFinder, PathfindingConfig
from report import Report, build_report, write_report

FORMAT_ERROR_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_COMMANDS = ("quit", "exit", "q")
QUERY_SEPARATOR = re.compile(r"[;,\uff1b\uff0c]")
MATCH_CUTOFF = 0.6


class QueryError(Exception):
    """Base class for user-facing query errors."""


class InputFormatError(QueryError):
    """The query text does not follow the required format."""


class StationNotFoundError(QueryError):
    """A station name could not be matched to any known station."""


class SameStationError(QueryError):
    """Starting and ending stations are identical."""


def _non_negative_int(value: str) -> int:
    """argparse type for non-negative integers."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("must not be negative")
    return number


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Beijing Subway fare calculation system")
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", dest="fmt", choices=("text", "json"), default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default="comprehensive",
                        help="path query mode (default: comprehensive)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name(s), comma separated, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser.parse_args(argv)


def parse_line_preference(value: Optional[str]) -> List[str]:
    """Split a comma-separated line preference string into a list of line names."""
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def parse_query(text: str) -> Tuple[str, str]:
    """
    Parse a query of the form "Starting Station; Ending Station".

    Raises:
        InputFormatError: If the text does not contain exactly two non-empty parts.
    """
    if not text or not text.strip():
        raise InputFormatError(FORMAT_ERROR_MESSAGE)
    parts = QUERY_SEPARATOR.split(text)
    if len(parts) != 2:
        raise InputFormatError(FORMAT_ERROR_MESSAGE)
    origin, destination = parts[0].strip(), parts[1].strip()
    if not origin or not destination:
        raise InputFormatError(FORMAT_ERROR_MESSAGE)
    return origin, destination


def _normalize(name: str) -> str:
    """Normalize a station name for lenient comparison."""
    return re.sub(r"[\s\-\u00b7]", "", name).replace("\u7ad9", "").lower()


def resolve_station(graph: Graph, raw: str, role: str) -> Tuple[str, Optional[str]]:
    """
    Map user input to an official station name.

    Matching order: exact name, normalized name, nearest name by similarity.

    Returns:
        (official station name, notice message or None when matched exactly).

    Raises:
        StationNotFoundError: If no station is similar enough.
    """
    if graph.has_station(raw):
        return raw, None

    names = graph.station_names()
    normalized: dict = {}
    for name in names:
        normalized.setdefault(_normalize(name), name)

    key = _normalize(raw)
    if key in normalized:
        return normalized[key], None

    close = difflib.get_close_matches(raw, names, n=1, cutoff=MATCH_CUTOFF)
    if not close:
        close = [normalized[k] for k in difflib.get_close_matches(key, list(normalized), n=1, cutoff=MATCH_CUTOFF)]
    if close:
        matched = close[0]
        return matched, f"{role} station '{raw}' matched to nearest station '{matched}'"

    raise StationNotFoundError(
        f"{role} station '{raw}' does not exist, please check the station name"
    )


def run_query(
    text: str,
    graph: Graph,
    finder: PathFinder,
    config: PathfindingConfig,
    fmt: str,
    output_file: Optional[str] = None,
) -> Tuple[Report, List[str]]:
    """
    Execute one query end to end.

    Returns:
        (report, notices) where notices are informational messages about matching.

    Raises:
        QueryError: For any user-facing failure.
    """
    origin_raw, dest_raw = parse_query(text)
    notices: List[str] = []

    origin, notice = resolve_station(graph, origin_raw, "Starting")
    if notice:
        notices.append(notice)
    destination, notice = resolve_station(graph, dest_raw, "Ending")
    if notice:
        notices.append(notice)

    if origin == destination:
        raise SameStationError("Starting station cannot be the same as the ending station")

    try:
        route = finder.find_route(graph.number_of(origin), graph.number_of(destination), config)
    except NoPathError as exc:
        raise QueryError(f"No route found: {exc}") from exc
    except (ValueError, KeyError) as exc:
        raise QueryError(f"Path calculation failed: {exc}") from exc

    try:
        report = build_report(
            route,
            origin,
            destination,
            config.mode,
            fmt,
            max_transfers=config.max_transfers,
            line_preference=config.preferred_lines,
        )
    except (ValueError, TypeError, ArithmeticError) as exc:
        raise QueryError(f"Fare calculation failed: {exc}") from exc

    if output_file:
        try:
            write_report(report, output_file)
        except OSError as exc:
            notices.append(f"Warning: could not write output file '{output_file}': {exc}")

    return report, notices


def run_interactive(
    graph: Graph,
    finder: PathFinder,
    config: PathfindingConfig,
    fmt: str,
    output_file: Optional[str],
) -> int:
    """Run the continuous query loop until the user quits or input ends."""
    print("Beijing Subway fare calculator")
    print("Enter 'Starting Station; Ending Station' (or 'quit' to exit).")
    while True:
        try:
            line = input("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line.strip():
            continue
        if line.strip().lower() in EXIT_COMMANDS:
            break
        try:
            report, notices = run_query(line, graph, finder, config, fmt, output_file)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        for notice in notices:
            print(f"Notice: {notice}")
        print(report.content)
    print("Goodbye.")
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    args = parse_args(argv)

    try:
        manager = DataManager()
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        passed, issues = manager.check_integrity()
        print(manager.last_check_result)
        for issue in issues:
            print(f"  - {issue}")
        return 0 if passed else 1

    graph = manager.graph
    preferred = parse_line_preference(args.line_preference)
    known_lines = set(graph.lines())
    for line in preferred:
        if line not in known_lines:
            print(f"Warning: line '{line}' is not in the network; preference will have no effect")

    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    finder = PathFinder(graph)
    return run_interactive(graph, finder, config, args.fmt, args.output_file)
