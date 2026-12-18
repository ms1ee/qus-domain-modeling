"""Command-line interface: argument parsing, input validation, continuous queries and error handling."""

import argparse
import re
import sys

from src.data_loader import DataLoadError
from src.data_manager import DataManager
from src.fare_calculator import FareCalculationError
from src.models import Query
from src.pathfinding import (
    MODE_COMPREHENSIVE,
    PathfindingConfig,
    PathNotFoundError,
    ShortestPath,
    VALID_MODES,
)
from src.reporting import build_report, build_route, summarize, write_report

# Accepted separators between starting and ending station.
SEPARATOR_PATTERN = re.compile(r"[;；,，]")
INPUT_FORMAT_ERROR = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_WORDS = ("q", "quit", "exit")


class InputError(ValueError):
    """Raised for invalid user input (format, unknown station, same start and end)."""


def parse_query_text(text: str) -> tuple[str, str]:
    """Split 'Starting Station; Ending Station' into its two raw station names."""
    parts = [part.strip() for part in SEPARATOR_PATTERN.split(text)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise InputError(INPUT_FORMAT_ERROR)
    return parts[0], parts[1]


def resolve_query(dm: DataManager, text: str, mode: str, max_transfers: int | None,
                  preferred_lines: list[str]) -> Query:
    """Parse, standardize and validate a query line into a Query object."""
    start_raw, end_raw = parse_query_text(text)
    start = dm.standardize_station_name(start_raw)
    if start is None:
        raise InputError(
            f"Starting station '{start_raw}' does not exist, please check the station name"
        )
    end = dm.standardize_station_name(end_raw)
    if end is None:
        raise InputError(
            f"Ending station '{end_raw}' does not exist, please check the station name"
        )
    if start == end:
        raise InputError("Starting station cannot be the same as the ending station")
    return Query(start, end, mode, max_transfers, list(preferred_lines))


def compute_route(dm: DataManager, query: Query):
    """Run the path search and fare calculation for a validated query."""
    config = PathfindingConfig(
        mode=query.mode,
        max_transfers=query.max_transfers,
        preferred_lines=query.preferred_lines,
    )
    source = dm.get_station_number(query.start_station)
    target = dm.get_station_number(query.end_station)
    search = ShortestPath(dm.graph, source, config)
    stations, edges = search.path_with_edges(target)
    route = build_route(stations, edges, dm.number_to_name)
    summary = summarize(route)
    return route, summary


def parse_line_preference(value: str | None) -> list[str]:
    """Parse '--line_preference' (comma-separated line names) into a list."""
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation and optimal route query tool.",
    )
    parser.add_argument("--output_file", default=None,
                        help="Append query results to this file.")
    parser.add_argument("--format", dest="output_format", choices=("text", "json"),
                        default="text", help="Output format (default: text).")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_COMPREHENSIVE,
                        help="Path query mode (default: comprehensive).")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of allowed transfers.")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line(s), e.g. 'Line 1' or comma-separated list.")
    parser.add_argument("--check_data", action="store_true",
                        help="Run data integrity check and exit.")
    return parser


def run_interactive(dm: DataManager, mode: str, max_transfers: int | None,
                    preferred_lines: list[str], output_format: str, output_file: str | None,
                    input_func=input, output=print) -> None:
    """Continuous query loop. Ends on 'q', EOF or Ctrl+C."""
    output("Beijing Subway fare query. Enter 'Starting Station; Ending Station' "
           "(or 'q' to quit).")
    while True:
        try:
            raw = input_func("> ")
        except (EOFError, KeyboardInterrupt):
            output("")
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break
        try:
            query = resolve_query(dm, text, mode, max_transfers, preferred_lines)
            route, summary = compute_route(dm, query)
            report = build_report(query, route, summary, output_format, output_file)
            output(report.content)
            if output_file:
                write_report(report)
                output(f"Result appended to {output_file}")
        except InputError as exc:
            output(f"Error: {exc}")
        except PathNotFoundError as exc:
            output(f"Error: {exc}")
        except FareCalculationError as exc:
            output(f"Fare calculation error: {exc}")
        except OSError as exc:
            output(f"File error: {exc}")
        except Exception as exc:  # last-resort guard to keep the session alive
            output(f"Unexpected error while processing query: {exc}")


def run(argv=None, input_func=input, output=print) -> int:
    """Program logic. Returns a process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        dm = DataManager()
    except DataLoadError as exc:
        output(f"Error: {exc}")
        return 1

    if args.check_data:
        result = dm.check_integrity()
        output(result.format())
        return 0 if result.passed else 1

    preferred = parse_line_preference(args.line_preference)
    for line in preferred:
        if line not in dm.lines:
            output(f"Warning: line '{line}' is not present in the network data")

    run_interactive(
        dm,
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
        output_format=args.output_format,
        output_file=args.output_file,
        input_func=input_func,
        output=output,
    )
    return 0


def main(argv=None) -> int:
    """Entry point used by src/main.py."""
    try:
        return run(argv)
    except KeyboardInterrupt:
        print()
        return 130


if __name__ == "__main__":
    sys.exit(main())
