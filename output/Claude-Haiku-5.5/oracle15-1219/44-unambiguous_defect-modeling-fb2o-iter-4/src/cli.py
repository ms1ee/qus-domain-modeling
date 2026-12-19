"""Command-line interface for the Beijing Subway fare calculation system.

Supports:
  * interactive continuous queries ("Starting Station; Ending Station")
  * single non-interactive query through --query
  * data integrity check through --check_data
  * export of results through --output_file and --format
"""

import argparse
import re
from dataclasses import dataclass
from typing import List, Optional, Tuple

from data_loader import DataLoadError
from data_manager import check_data_integrity
from models import Query, normalize_line_name
from network import RouteResult, StationNotFoundError, SubwayNetwork
from pathfinding import (
    MODE_COMPREHENSIVE,
    MODE_LEAST_TRANSFER,
    MODE_SHORTEST_DISTANCE,
    PathfindingConfig,
    PathNotFoundError,
    VALID_MODES,
)
from report import FORMAT_JSON, FORMAT_TEXT, Report, create_report, write_report

INPUT_FORMAT_ERROR = (
    "Input format incorrect, please use 'Starting Station; Ending Station' format"
)
EXIT_WORDS = {"quit", "exit", "q"}
SEPARATOR_PATTERN = re.compile(r"[;；,，]")
LINE_SEPARATOR_PATTERN = re.compile(r"[,，;；]")


class QueryError(Exception):
    """User-facing error raised while validating or executing a query."""


@dataclass
class QuerySettings:
    """Settings derived from command-line arguments."""

    mode: str = MODE_SHORTEST_DISTANCE
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None
    output_file: Optional[str] = None
    fmt: str = FORMAT_TEXT


def _non_negative_int(text: str) -> int:
    """argparse type helper for non-negative integers."""
    try:
        value = int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: '{text}'") from exc
    if value < 0:
        raise argparse.ArgumentTypeError("max_transfers must be a non-negative integer")
    return value


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI)."
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="export query results to this file path",
    )
    parser.add_argument(
        "--format",
        dest="fmt",
        choices=[FORMAT_TEXT, FORMAT_JSON],
        default=FORMAT_TEXT,
        help="output format: text or json (default: text)",
    )
    parser.add_argument(
        "--mode",
        choices=list(VALID_MODES),
        default=MODE_SHORTEST_DISTANCE,
        help="path query mode (default: shortest_distance)",
    )
    parser.add_argument(
        "--max_transfers",
        type=_non_negative_int,
        default=None,
        help="maximum number of allowed transfers (default: unlimited)",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help="preferred line(s), e.g. 'Line 1' (comma separated for several)",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="run data integrity check and exit",
    )
    parser.add_argument(
        "--query",
        default=None,
        help="run a single query non-interactively, e.g. 'Dongsi; Pingguoyuan'",
    )
    return parser.parse_args(argv)


def parse_line_preference(text: Optional[str]) -> List[str]:
    """Split a --line_preference value into a list of line names."""
    if not text:
        return []
    return [part.strip() for part in LINE_SEPARATOR_PATTERN.split(text) if part.strip()]


def parse_query_text(text: Optional[str]) -> Tuple[str, str]:
    """Split user input 'Starting Station; Ending Station' into two names."""
    if text is None:
        raise QueryError(INPUT_FORMAT_ERROR)
    parts = [part.strip() for part in SEPARATOR_PATTERN.split(text)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise QueryError(INPUT_FORMAT_ERROR)
    return parts[0], parts[1]


def _nonexistent_message(role: str, raw: str, suggestions: List[str]) -> str:
    """Build the 'station does not exist' message with optional suggestions."""
    message = (
        f"{role} station '{raw}' does not exist, please check the station name"
    )
    if suggestions:
        message += f" (did you mean: {', '.join(suggestions)}?)"
    return message


def build_query(network: SubwayNetwork, text: str, settings: QuerySettings) -> Query:
    """Validate raw user input and build a Query object.

    Performs format validation, station name standardization, station
    existence checks and logical checks.
    """
    start_text, end_text = parse_query_text(text)
    try:
        start = network.resolve_station(start_text)
    except StationNotFoundError as exc:
        raise QueryError(
            _nonexistent_message("Starting", start_text, exc.suggestions)
        ) from exc
    try:
        end = network.resolve_station(end_text)
    except StationNotFoundError as exc:
        raise QueryError(
            _nonexistent_message("Ending", end_text, exc.suggestions)
        ) from exc
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")
    preferred = parse_line_preference(settings.line_preference)
    return Query(
        start=start,
        end=end,
        mode=settings.mode,
        max_transfers=settings.max_transfers,
        line_preference=", ".join(preferred),
    )


def execute_query(
    network: SubwayNetwork, text: str, settings: QuerySettings
) -> Tuple[Query, RouteResult]:
    """Validate and execute one query, returning the query and its route."""
    query = build_query(network, text, settings)
    config = PathfindingConfig(
        mode=settings.mode,
        max_transfers=settings.max_transfers,
        preferred_lines=parse_line_preference(settings.line_preference),
    )
    try:
        result = network.route(query.start, query.end, config)
    except PathNotFoundError as exc:
        limit = (
            f"{settings.max_transfers}"
            if settings.max_transfers is not None
            else "unlimited"
        )
        raise QueryError(
            f"No path found from '{query.start}' to '{query.end}' "
            f"(max transfers: {limit})"
        ) from exc
    except ValueError as exc:
        raise QueryError(f"Path calculation error: {exc}") from exc
    return query, result


def handle_query(
    network: SubwayNetwork, text: str, settings: QuerySettings
) -> bool:
    """Run a query, print the report and optionally export it.

    Returns True on success, False when an error was reported.
    """
    try:
        query, result = execute_query(network, text, settings)
    except QueryError as exc:
        print(f"Error: {exc}")
        return False
    except Exception as exc:  # pylint: disable=broad-except
        print(f"Error: unexpected failure during path calculation: {exc}")
        return False

    try:
        report: Report = create_report(query, result, settings.fmt)
    except Exception as exc:  # pylint: disable=broad-except
        print(f"Error: failed to generate report: {exc}")
        return False

    print(report.content)

    if settings.output_file:
        try:
            saved = write_report(
                Report(format=report.format, content=report.content,
                       output_file=settings.output_file),
                settings.output_file,
            )
            print(f"Report written to: {saved}")
        except OSError as exc:
            print(f"Error: could not write output file '{settings.output_file}': {exc}")
            return False
    return True


def run_interactive(network: SubwayNetwork, settings: QuerySettings) -> int:
    """Continuous query loop; returns process exit code."""
    print("Beijing Subway Fare Calculator")
    print("Type 'Starting Station; Ending Station' to query, or 'quit' to exit.")
    while True:
        try:
            text = input("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not text.strip():
            continue
        if text.strip().lower() in EXIT_WORDS:
            break
        print()
        handle_query(network, text, settings)
        print()
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    """CLI entry point. Returns the process exit code."""
    args = parse_args(argv)

    try:
        network = SubwayNetwork()
    except DataLoadError as exc:
        print(f"Error: {exc}")
        return 1
    except Exception as exc:  # pylint: disable=broad-except
        print(f"Error: failed to build subway network: {exc}")
        return 1

    if args.check_data:
        integrity = check_data_integrity(network)
        print(integrity.render())
        return 0 if integrity.ok else 1

    preferred = parse_line_preference(args.line_preference)
    if preferred:
        known = {normalize_line_name(line) for line in network.line_names()}
        unknown = [p for p in preferred if normalize_line_name(p) not in known]
        if unknown:
            print(
                "Warning: preferred line(s) not found in data: "
                + ", ".join(unknown)
            )

    settings = QuerySettings(
        mode=args.mode,
        max_transfers=args.max_transfers,
        line_preference=args.line_preference,
        output_file=args.output_file,
        fmt=args.fmt,
    )

    if args.query is not None:
        return 0 if handle_query(network, args.query, settings) else 1

    return run_interactive(network, settings)


__all__ = [
    "QueryError",
    "QuerySettings",
    "parse_args",
    "parse_line_preference",
    "parse_query_text",
    "build_query",
    "execute_query",
    "handle_query",
    "run_interactive",
    "main",
    "MODE_COMPREHENSIVE",
    "MODE_LEAST_TRANSFER",
]
