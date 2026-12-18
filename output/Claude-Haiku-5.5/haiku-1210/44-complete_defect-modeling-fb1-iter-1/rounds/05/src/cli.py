"""Command-line interface: argument parsing, input validation and the query loop."""

import argparse
import json
import sys
from typing import Callable, List, Optional, Tuple

try:
    from .data_loader import SubwayNetwork
    from .pathfinding import VALID_MODES, PathfindingConfig
    from .report import build_report_dict, create_report, export_report
    from .route_service import QueryError, QueryResult, RouteService
except ImportError:
    from data_loader import SubwayNetwork
    from pathfinding import VALID_MODES, PathfindingConfig
    from report import build_report_dict, create_report, export_report
    from route_service import QueryError, QueryResult, RouteService

EXIT_WORDS = ("quit", "exit", "q")


class InputFormatError(Exception):
    """Raised when a query line does not follow the 'Starting Station; Ending Station' format."""


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (interactive CLI).",
    )
    parser.add_argument("--output_file", type=str, default=None,
                        help="export query results to this file")
    parser.add_argument("--format", dest="format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", type=str, default=None,
                        help="preferred line name, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser


def parse_query_input(text: str) -> Tuple[str, str]:
    """Split a 'Starting Station; Ending Station' input line.

    Raises:
        InputFormatError: If the separator is missing or a station part is empty.
    """
    message = "Input format incorrect, please use 'Starting Station; Ending Station' format"
    if ";" not in text:
        raise InputFormatError(message)
    parts = [part.strip() for part in text.split(";")]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise InputFormatError(message)
    return parts[0], parts[1]


def standardize_station_name(name: str, network: SubwayNetwork, label: str) -> str:
    """Map a user-entered station name to the official station name.

    Accepts the exact name, names with or without the trailing '站', and
    case-insensitive matches.

    Raises:
        QueryError: If no matching official station exists.
    """
    candidate = name.strip()
    names = network.station_to_number
    if candidate in names:
        return candidate
    if candidate.endswith("站") and candidate[:-1] in names:
        return candidate[:-1]
    if candidate + "站" in names:
        return candidate + "站"
    lowered = {official.lower(): official for official in names}
    if candidate.lower() in lowered:
        return lowered[candidate.lower()]
    raise QueryError(f"{label} station '{name}' does not exist, please check the station name")


def validate_query(text: str, network: SubwayNetwork) -> Tuple[str, str]:
    """Parse and validate a full query line, returning official station names.

    Raises:
        InputFormatError, QueryError: On format, existence, or logic errors.
    """
    raw_start, raw_end = parse_query_input(text)
    start = standardize_station_name(raw_start, network, "Starting")
    end = standardize_station_name(raw_end, network, "Ending")
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")
    return start, end


def build_config(args: argparse.Namespace) -> PathfindingConfig:
    """Create a ``PathfindingConfig`` from parsed command-line arguments."""
    preferred = [args.line_preference] if args.line_preference else []
    return PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                             preferred_lines=preferred)


def run_session(args: argparse.Namespace, network: SubwayNetwork, service: RouteService,
                input_func: Callable[[str], str] = input,
                output_func: Callable[[str], None] = print) -> int:
    """Run the continuous query loop until the user quits.

    Each successful query is printed and, if ``--output_file`` is set, appended
    to the session export (rewritten after every query).

    Returns:
        Process exit code (0 on normal termination).
    """
    session_items: List = []
    output_func("Beijing Subway Fare Calculator")
    output_func("Enter a query as 'Starting Station; Ending Station' (or 'quit' to exit).")

    while True:
        try:
            raw = input_func("> ")
        except (EOFError, KeyboardInterrupt):
            output_func("")
            break

        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break

        try:
            start, end = validate_query(text, network)
            result = service.query(start, end, build_config(args))
        except InputFormatError as exc:
            output_func(f"Error: {exc}")
            continue
        except QueryError as exc:
            output_func(f"Error: {exc}")
            continue
        except Exception as exc:  # noqa: BLE001 - keep the session alive on unexpected errors
            output_func(f"Error: unexpected failure while calculating the route: {exc}")
            continue

        try:
            report = create_report(result, args.format)
        except Exception as exc:  # noqa: BLE001
            output_func(f"Error: unable to render the report: {exc}")
            continue
        output_func(report.content)

        if args.output_file:
            try:
                if args.format == "json":
                    session_items.append(build_report_dict(result))
                    body = json.dumps(session_items, ensure_ascii=False, indent=2)
                else:
                    session_items.append(report.content)
                    body = "\n\n".join(session_items) + "\n"
                export_report(body, args.output_file)
                output_func(f"Result exported to {args.output_file}")
            except OSError as exc:
                output_func(f"Error: unable to write output file: {exc}")

    output_func("Goodbye!")
    return 0
