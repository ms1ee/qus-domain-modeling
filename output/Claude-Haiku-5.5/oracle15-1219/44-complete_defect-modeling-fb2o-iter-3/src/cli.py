"""Command-line interface for the Beijing Subway fare calculation system.

The user enters queries in the form ``Starting Station; Ending Station``.
Queries are processed continuously until the user types ``quit``.
Command-line options control output format, output file, path mode,
transfer limit, line preference and the data integrity check.
"""
from __future__ import annotations

import argparse
import sys
from typing import Callable, List, Optional, Sequence, TextIO, Tuple

from data_checker import DataIntegrityChecker
from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from fare_calculator import FareCalculationError, calculate_fare
from models import Query, SubwayDataError, SubwayNetwork
from pathfinding import (
    MODE_SHORTEST_DISTANCE,
    VALID_MODES,
    PathNotFoundError,
    PathfindingConfig,
    find_route,
)
from reporting import Report, ReportGenerator, write_report

PROMPT = "Enter query as 'Starting Station; Ending Station' (or 'quit' to exit): "
EXIT_WORDS = {"quit", "exit", "q"}
FORMAT_ERROR_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class InputFormatError(ValueError):
    """Raised when the query text does not follow the required format."""


class StationNotFoundError(ValueError):
    """Raised when a station name does not exist in the network."""


class QueryValidationError(ValueError):
    """Raised when a query is logically invalid."""


class CalculationError(RuntimeError):
    """Raised when path or fare calculation fails unexpectedly."""


def _non_negative_int(value: str) -> int:
    """argparse type: parse a non-negative integer."""
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected an integer, got {value!r}")
    if number < 0:
        raise argparse.ArgumentTypeError("value must be non-negative")
    return number


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        prog="beijing_subway_fare",
        description="Beijing Subway shortest-path and fare calculator.",
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), comma separated, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser.parse_args(argv)


def parse_line_preference(text: Optional[str]) -> List[str]:
    """Split a comma-separated line preference string into line names."""
    if not text:
        return []
    return [item.strip() for item in text.split(",") if item.strip()]


def parse_query_text(text: str) -> Tuple[str, str]:
    """Split ``Starting Station; Ending Station`` into its two parts.

    Both ASCII and full-width semicolons are accepted.

    Raises:
        InputFormatError: if the separator is missing or a part is empty.
    """
    normalized = (text or "").strip().replace("\uff1b", ";")
    if normalized.count(";") != 1:
        raise InputFormatError(FORMAT_ERROR_MESSAGE)
    start, end = (part.strip() for part in normalized.split(";"))
    if not start or not end:
        raise InputFormatError(FORMAT_ERROR_MESSAGE)
    return start, end


def validate_query(network: SubwayNetwork, start_text: str, end_text: str) -> Tuple[str, str]:
    """Standardize station names and check logical constraints.

    Returns:
        The official (standardized) starting and ending station names.

    Raises:
        StationNotFoundError: if a station name does not exist.
        QueryValidationError: if the start and end stations are identical.
    """
    start = network.resolve_station(start_text)
    if start is None:
        raise StationNotFoundError(
            f"Starting station '{start_text}' does not exist, please check the station name")
    end = network.resolve_station(end_text)
    if end is None:
        raise StationNotFoundError(
            f"Ending station '{end_text}' does not exist, please check the station name")
    if start == end:
        raise QueryValidationError("Starting station cannot be the same as the ending station")
    return start, end


def process_query(network: SubwayNetwork, config: PathfindingConfig, text: str,
                  fmt: str, generator: ReportGenerator) -> Report:
    """Run one complete query: parse, validate, route, fare and report.

    Raises:
        InputFormatError, StationNotFoundError, QueryValidationError: input problems.
        PathNotFoundError: no route satisfies the constraints.
        FareCalculationError: fare could not be computed.
        CalculationError: unexpected failure in path computation.
    """
    start_text, end_text = parse_query_text(text)
    start, end = validate_query(network, start_text, end_text)

    try:
        route = find_route(network, start, end, config)
    except PathNotFoundError:
        raise
    except Exception as exc:  # unexpected path computation failure
        raise CalculationError(f"path calculation failed: {exc}") from exc

    try:
        fare = calculate_fare(route.total_distance_meters)
    except FareCalculationError as exc:
        raise FareCalculationError(f"fare calculation failed: {exc}") from exc

    query = Query(
        start_station=start,
        end_station=end,
        mode=config.mode,
        max_transfers=config.max_transfers,
        line_preference=list(config.preferred_lines),
    )
    return generator.generate(route, query, fare, fmt)


def run_data_check(network: SubwayNetwork, out: TextIO) -> int:
    """Run the integrity check, print the result, and return an exit code."""
    report = DataIntegrityChecker(network).run()
    print(report.format(), file=out)
    return 0 if report.all_ok else 1


def run_query_loop(network: SubwayNetwork, config: PathfindingConfig, fmt: str,
                   output_file: Optional[str], input_func: Callable[[str], str],
                   out: TextIO) -> int:
    """Process queries continuously until the user quits or input ends."""
    generator = ReportGenerator()
    while True:
        try:
            text = input_func(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print(file=out)
            break

        stripped = (text or "").strip()
        if stripped.lower() in EXIT_WORDS:
            break
        if not stripped:
            continue

        try:
            report = process_query(network, config, stripped, fmt, generator)
        except (InputFormatError, StationNotFoundError, QueryValidationError) as exc:
            print(f"Error: {exc}", file=out)
            continue
        except PathNotFoundError as exc:
            print(f"Path error: {exc}", file=out)
            continue
        except (FareCalculationError, CalculationError) as exc:
            print(f"Calculation error: {exc}", file=out)
            continue
        except Exception as exc:  # last-resort guard to keep the loop alive
            print(f"Unexpected error: {exc}", file=out)
            continue

        print(report.content, file=out)
        if output_file:
            try:
                write_report(report, output_file, append=True)
                print(f"Result appended to {output_file}", file=out)
            except OSError as exc:
                print(f"Error: could not write output file: {exc}", file=out)
    return 0


def main(argv: Optional[Sequence[str]] = None,
         input_func: Callable[[str], str] = input,
         out: Optional[TextIO] = None) -> int:
    """Program entry point.

    Args:
        argv: command-line arguments (defaults to sys.argv[1:]).
        input_func: function used to read user queries (injectable for testing).
        out: output stream (defaults to sys.stdout).

    Returns:
        Process exit code (0 on success).
    """
    out = out or sys.stdout
    args = parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
        network = SubwayNetwork.from_data(data)
    except (OSError, DataLoadError, SubwayDataError, KeyError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=out)
        return 1

    if args.check_data:
        return run_data_check(network, out)

    preferred = parse_line_preference(args.line_preference)
    unknown = [line for line in preferred if line not in network.lines]
    if unknown:
        print(f"Warning: unknown line(s) in preference: {', '.join(unknown)}", file=out)

    try:
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                                   preferred_lines=preferred)
    except ValueError as exc:
        print(f"Error: invalid option: {exc}", file=out)
        return 2

    print("Beijing Subway Fare Calculation System", file=out)
    print(f"Mode: {config.mode} | Format: {args.format} | "
          f"Max transfers: {'unlimited' if config.max_transfers is None else config.max_transfers} | "
          f"Line preference: {', '.join(preferred) or 'none'}", file=out)
    return run_query_loop(network, config, args.format, args.output_file, input_func, out)
