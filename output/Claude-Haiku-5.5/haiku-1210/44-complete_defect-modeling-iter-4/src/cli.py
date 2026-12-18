"""Command-line interface for the Beijing Subway fare calculator.

Run with ``python -m src``. Options:
    --output_file PATH     export the latest query result to PATH (overwritten each query)
    --format {text,json}   output format
    --mode {shortest_distance,least_transfer,comprehensive}
    --max_transfers N      maximum number of transfers allowed
    --line_preference LINE preferred line, e.g. "Line 1"
    --check_data           run data integrity checks and exit
"""

import argparse
import sys
from datetime import datetime
from typing import Callable, List, Optional, Tuple

from .data_manager import DataIntegrityChecker, DataManager
from .models import Query, Route
from .network import SubwayNetwork
from .pathfinding import (
    MODE_SHORTEST_DISTANCE,
    VALID_MODES,
    PathfindingConfig,
    ShortestPath,
)
from .report import PathReport, build_route, render_report

INPUT_FORMAT_ERROR = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_COMMANDS = ("q", "quit", "exit")


class QueryError(Exception):
    """A user-facing error raised while answering a query."""


def parse_query_input(text: str) -> Tuple[str, str]:
    """Split 'Starting Station; Ending Station' into its two parts."""
    if text.count(";") != 1:
        raise QueryError(INPUT_FORMAT_ERROR)
    start, end = (part.strip() for part in text.split(";"))
    if not start or not end:
        raise QueryError(INPUT_FORMAT_ERROR)
    return start, end


def answer_query(network: SubwayNetwork, text: str, config: PathfindingConfig) -> Tuple[Query, Route]:
    """Validate the input, compute the optimal route and its fare.

    Raises:
        QueryError: With a user-facing message for any invalid or unanswerable query.
    """
    start_raw, end_raw = parse_query_input(text)

    start = network.resolve_station(start_raw)
    if start is None:
        raise QueryError(f"Starting station '{start_raw}' does not exist, please check the station name")
    end = network.resolve_station(end_raw)
    if end is None:
        raise QueryError(f"Ending station '{end_raw}' does not exist, please check the station name")
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")

    try:
        shortest = ShortestPath(network.graph, network.number_of(start), config)
    except (ValueError, KeyError) as exc:
        raise QueryError(f"Path calculation failed: {exc}") from exc

    try:
        route = build_route(network, shortest, end)
    except (ValueError, ArithmeticError, TypeError) as exc:
        raise QueryError(f"Route or fare calculation failed: {exc}") from exc

    if route is None:
        raise QueryError(f"No route found from '{start}' to '{end}' under the current settings")

    query = Query(
        start_station=start,
        end_station=end,
        mode=config.mode,
        max_transfers=config.max_transfers,
        line_preference=config.preferred_lines[0] if config.preferred_lines else None,
        timestamp=datetime.now(),
    )
    return query, route


def build_parser() -> argparse.ArgumentParser:
    """Create the argument parser."""
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Beijing Subway fare calculator: find the optimal route and fare between two stations.",
    )
    parser.add_argument("--output_file", default=None,
                        help="export the query result to this file (overwritten by each query)")
    parser.add_argument("--format", dest="output_format", choices=("text", "json"), default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed (default: unlimited)")
    parser.add_argument("--line_preference", default=None,
                        help='preferred line, e.g. "Line 1"')
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity checks and exit")
    return parser


def run_check_data(network: SubwayNetwork, output: Callable[[str], None] = print) -> int:
    """Run the integrity checker, print its report and return the exit code."""
    checker = DataIntegrityChecker(network)
    passed = checker.run()
    for line in checker.report_lines():
        output(line)
    return 0 if passed else 1


def run_interactive(
    network: SubwayNetwork,
    args: argparse.Namespace,
    config: PathfindingConfig,
    input_func: Callable[[str], str] = input,
    output: Callable[[str], None] = print,
) -> int:
    """Run the continuous query loop until the user quits or input ends."""
    output("Beijing Subway fare calculator.")
    output("Enter 'Starting Station; Ending Station' to query (or 'quit' to exit).")
    while True:
        try:
            raw = input_func("> ")
        except (EOFError, KeyboardInterrupt):
            output("")
            return 0
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            return 0

        try:
            query, route = answer_query(network, text, config)
        except QueryError as exc:
            output(str(exc))
            continue

        try:
            content = render_report(query, route, args.output_format)
        except (ValueError, TypeError, KeyError) as exc:
            output(f"Report generation failed: {exc}")
            continue
        output(content)

        if args.output_file:
            report = PathReport(args.output_format, content, args.output_file)
            try:
                path = report.save()
                output(f"Result exported to {path}")
            except OSError as exc:
                output(f"Failed to write output file: {exc}")


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        network = DataManager().load_network()
    except Exception as exc:  # Any load failure is reported to the user.
        print(f"Failed to load subway data: {exc}")
        return 1

    if args.check_data:
        return run_check_data(network)

    preferred = [args.line_preference] if args.line_preference else []
    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except ValueError as exc:
        parser.error(str(exc))
        return 2

    if preferred and preferred[0] not in network.line_names():
        print(f"Warning: line '{preferred[0]}' is not found in the network data; preference has no effect.")

    return run_interactive(network, args, config)


if __name__ == "__main__":
    sys.exit(main())
