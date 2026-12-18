"""Command-line interface for the Beijing Subway fare calculation system."""
from __future__ import annotations

import argparse
import re
import sys
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from data_loader import DATA_FILE_PATH, load_subway_data
from fare_calculator import Sum_money
from integrity import check_integrity
from models import PathSummary, Query, Route
from network import NoRouteError, StationNotFoundError, SubwayNetwork
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig
from reporting import build_report, summarize_route, write_report

QUIT_COMMANDS = ("q", "quit", "exit")
SEPARATOR_PATTERN = re.compile(r"\s*[;,，；]\s*")
INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
PROMPT = "Enter 'Starting Station; Ending Station' (or 'q' to quit): "


class InputFormatError(ValueError):
    """Raised when the query line does not contain exactly two station names."""


class QueryError(RuntimeError):
    """Raised for user-facing query failures (unknown station, no route, fare failure)."""


@dataclass
class CLISession:
    """State of one interactive session."""

    session_id: str
    started_at: str
    query_count: int = 0


def parse_query_input(text: str) -> tuple[str, str]:
    """Split a 'Starting Station; Ending Station' line into two station names.

    Commas and semicolons are both accepted as separators.

    Raises:
        InputFormatError: If the line does not contain exactly two non-empty names.
    """
    parts = SEPARATOR_PATTERN.split(text.strip())
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    return parts[0].strip(), parts[1].strip()


def parse_line_preference(value: Optional[str]) -> list[str]:
    """Parse a comma-separated line preference string into a list of line names."""
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def _resolve_station(network: SubwayNetwork, text: str, label: str) -> str:
    """Resolve user input to an official station name, reporting fuzzy matches."""
    try:
        official = network.resolve_station(text)
    except StationNotFoundError:
        raise QueryError(f"{label} station '{text}' does not exist, please check the station name")
    if official != text.strip():
        print(f"Notice: {label.lower()} station '{text.strip()}' matched to '{official}'")
    return official


def answer_query(
    network: SubwayNetwork,
    start_text: str,
    end_text: str,
    config: PathfindingConfig,
) -> tuple[str, str, Route, PathSummary]:
    """Resolve stations, compute the route and fare, and build the summary.

    Returns:
        ``(start, end, route, summary)`` with official station names.

    Raises:
        QueryError: For any user-facing failure.
    """
    start = _resolve_station(network, start_text, "Starting")
    end = _resolve_station(network, end_text, "Ending")
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")
    try:
        route = network.find_route(start, end, config)
    except NoRouteError as exc:
        raise QueryError(str(exc))
    except Exception as exc:  # path calculation exception handling
        raise QueryError(f"Path calculation failed: {exc}")
    try:
        fare = Sum_money(route.total_distance_m)
    except (TypeError, ValueError) as exc:  # fare calculation exception handling
        raise QueryError(f"Fare calculation failed: {exc}")
    summary = summarize_route(route, fare)
    return start, end, route, summary


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (interactive CLI)."
    )
    parser.add_argument("--output_file", default=None,
                        help="Append query results to this file.")
    parser.add_argument("--format", dest="format", choices=["text", "json"], default="text",
                        help="Output format: text or json (default: text).")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_SHORTEST_DISTANCE,
                        help="Path query mode (default: shortest_distance).")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of transfers allowed.")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line, e.g. 'Line 1' (comma-separated for several).")
    parser.add_argument("--check_data", action="store_true",
                        help="Run the data integrity check and exit.")
    return parser


def run_interactive(network: SubwayNetwork, args: argparse.Namespace, config: PathfindingConfig) -> None:
    """Run the continuous query loop until the user quits or input ends."""
    session = CLISession(
        session_id=uuid.uuid4().hex,
        started_at=datetime.now().isoformat(timespec="seconds"),
    )
    print(f"Beijing Subway fare calculator (session {session.session_id[:8]}, started {session.started_at})")
    while True:
        try:
            raw = input(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in QUIT_COMMANDS:
            break
        try:
            start_text, end_text = parse_query_input(text)
            start, end, route, summary = answer_query(network, start_text, end_text, config)
        except (InputFormatError, QueryError) as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # last-resort guard so the session survives
            print(f"Error: unexpected failure while processing query: {exc}")
            continue

        session.query_count += 1
        query = Query(
            start_station=start,
            end_station=end,
            mode=config.mode,
            max_transfers=config.max_transfers,
            line_preference=", ".join(config.preferred_lines) if config.preferred_lines else None,
            output_format=args.format,
            output_file=args.output_file,
        )
        report = build_report(query, route, summary, args.format)
        print(report.content)
        print()
        if args.output_file:
            try:
                write_report(args.output_file, report.content)
                print(f"Result appended to {args.output_file}")
            except OSError as exc:
                print(f"Error: could not write output file: {exc}")


def main(argv: Optional[list[str]] = None) -> int:
    """CLI entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        data = load_subway_data(DATA_FILE_PATH)
        network = SubwayNetwork.from_data(data, data_source=DATA_FILE_PATH)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Error: could not load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = check_integrity(network)
        print(f"Data integrity check: {'PASSED' if report.passed else 'FAILED'}")
        for issue in report.issues:
            print(f"  {issue}")
        if not report.issues:
            print("  No issues found.")
        return 0 if report.passed else 1

    preferred = parse_line_preference(args.line_preference)
    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except ValueError as exc:
        parser.error(str(exc))
        return 2

    known_lines = set(network.all_line_names())
    for line in preferred:
        if line not in known_lines:
            print(f"Warning: line preference '{line}' is not a known line")

    run_interactive(network, args, config)
    return 0
