"""Command-line interface for the Beijing Subway fare calculation system."""

from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
from typing import Callable, List, Optional, Sequence, Tuple

from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from data_manager import DataManager
from fare_calculator import Sum_money  # noqa: F401  (fare module is part of the pipeline)
from models import Query
from network import SubwayNetwork
from pathfinding import MODE_SHORTEST_DISTANCE, MODES, PathfindingConfig
from report import FORMAT_TEXT, SUPPORTED_FORMATS, Report, render_report
from route_planner import (
    FareCalculationError,
    RoutePlanningError,
    plan_route,
)


class InputFormatError(Exception):
    """The query string does not follow the 'Starting Station; Ending Station' format."""


class StationNotFoundError(Exception):
    """A station name does not exist in the system."""


class LogicalValidationError(Exception):
    """The query is logically invalid (e.g. identical start and end)."""


EXIT_COMMANDS = ("quit", "exit", "q")
_SEPARATOR_PATTERN = re.compile(r"[;；]")
PROMPT = "Enter 'Starting Station; Ending Station' (or 'quit' to exit): "


def _non_negative_int(value: str) -> int:
    """argparse type for non-negative integers."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: {value!r}") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value must be non-negative")
    return number


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway route and fare calculator.",
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="Export the result of each query to this file (overwritten per query).",
    )
    parser.add_argument(
        "--format",
        dest="output_format",
        choices=SUPPORTED_FORMATS,
        default=FORMAT_TEXT,
        help="Output format: text or json (default: text).",
    )
    parser.add_argument(
        "--mode",
        choices=MODES,
        default=MODE_SHORTEST_DISTANCE,
        help="Path query mode (default: shortest_distance).",
    )
    parser.add_argument(
        "--max_transfers",
        type=_non_negative_int,
        default=None,
        help="Maximum number of allowed transfers.",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help="Preferred line(s), e.g. 'Line 1' (comma-separated for several).",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="Run the data integrity check and exit.",
    )
    return parser


def parse_query_input(text: str) -> Tuple[str, str]:
    """Split a query of the form 'Starting Station; Ending Station'.

    Raises:
        InputFormatError: If the format is wrong or a station name is empty.
    """
    parts = _SEPARATOR_PATTERN.split(text)
    if len(parts) != 2:
        raise InputFormatError(
            "Input format incorrect, please use 'Starting Station; Ending Station' format"
        )
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(
            "Input format incorrect, please use 'Starting Station; Ending Station' format"
        )
    return start, end


def resolve_query_stations(network: SubwayNetwork, start_raw: str, end_raw: str) -> Tuple[str, str]:
    """Standardise and validate the start and end station names.

    Raises:
        StationNotFoundError: If a station does not exist.
        LogicalValidationError: If start and end are the same station.
    """
    start = network.resolve_station_name(start_raw)
    if start is None:
        raise StationNotFoundError(
            f"Starting station '{start_raw}' does not exist, please check the station name"
        )
    end = network.resolve_station_name(end_raw)
    if end is None:
        raise StationNotFoundError(
            f"Ending station '{end_raw}' does not exist, please check the station name"
        )
    if start == end:
        raise LogicalValidationError("Starting station cannot be the same as the ending station")
    return start, end


def run_query(
    network: SubwayNetwork,
    config: PathfindingConfig,
    start: str,
    end: str,
    output_format: str,
) -> Report:
    """Plan a route and render its report."""
    route = plan_route(network, start, end, config)
    query = Query(
        start_station_name=start,
        end_station_name=end,
        mode=config.mode,
        timestamp=datetime.datetime.now(),
    )
    return render_report(route, query, output_format)


def build_config(args: argparse.Namespace, network: SubwayNetwork) -> Tuple[PathfindingConfig, List[str]]:
    """Create the path configuration from parsed arguments.

    Returns:
        The configuration and a list of preferred line names unknown to the dataset.
    """
    preferred: List[str] = []
    if args.line_preference:
        preferred = [item.strip() for item in args.line_preference.split(",") if item.strip()]
    known = set(network.line_names())
    unknown = [line for line in preferred if line not in known]
    config = PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
    )
    return config, unknown


def run_interactive(
    network: SubwayNetwork,
    config: PathfindingConfig,
    output_format: str,
    output_file: Optional[str],
    input_func: Callable[[str], str] = input,
    out: Callable[[str], None] = print,
) -> int:
    """Run the continuous query loop until the user quits.

    Returns:
        Process exit code (0 on normal termination).
    """
    out("Beijing Subway Fare Calculator")
    out("Type 'quit' to exit.")
    while True:
        try:
            raw = input_func(PROMPT)
        except (EOFError, KeyboardInterrupt):
            out("")
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break

        try:
            start_raw, end_raw = parse_query_input(text)
            start, end = resolve_query_stations(network, start_raw, end_raw)
        except (InputFormatError, StationNotFoundError, LogicalValidationError) as exc:
            out(f"Error: {exc}")
            continue

        try:
            report = run_query(network, config, start, end, output_format)
        except FareCalculationError as exc:
            out(f"Fare calculation error: {exc}")
            continue
        except RoutePlanningError as exc:
            out(f"Path calculation error: {exc}")
            continue
        except Exception as exc:  # pragma: no cover - defensive fallback
            out(f"Unexpected error while processing query: {exc}")
            continue

        out(report.content)
        if output_file:
            try:
                report.write(output_file)
                out(f"Result written to {output_file}")
            except OSError as exc:
                out(f"Error: cannot write output file '{output_file}': {exc}")
    out("Goodbye.")
    return 0


def main(argv: Optional[Sequence[str]] = None, input_func: Callable[[str], str] = input) -> int:
    """Program entry point.

    Args:
        argv: Command-line arguments (defaults to ``sys.argv[1:]``).
        input_func: Function used to read user input (injectable for testing).

    Returns:
        Process exit code.
    """
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        network = SubwayNetwork.from_data(data)
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        print(f"Error: invalid subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = DataManager(data).check_integrity()
        print(report.render())
        return 0 if report.passed else 1

    config, unknown_lines = build_config(args, network)
    for line in unknown_lines:
        print(f"Warning: preferred line '{line}' is not a known line in the dataset")

    return run_interactive(
        network,
        config,
        args.output_format,
        args.output_file,
        input_func=input_func,
    )
