"""Command-line interface: argument parsing, input validation and the query loop."""

from __future__ import annotations

import argparse
from typing import Sequence

from data_loader import DATA_FILE_PATH, load_subway_data
from data_manager import SubwayDataManager
from network import SubwayNetwork
from pathfinding import VALID_MODES, PathfindingConfig
from report import build_report
from route_planner import RouteError, plan_route

EXIT_COMMANDS = ("quit", "exit", "q")
INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class QueryFormatError(ValueError):
    """Raised when a user query does not follow the 'Start; End' format."""


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        prog="beijing_subway_fare",
        description="Beijing Subway shortest-path and fare calculator.",
    )
    parser.add_argument("--output_file", default=None,
                        help="Append query results to this file.")
    parser.add_argument("--format", dest="format", choices=("text", "json"), default="text",
                        help="Output format: text or json (default: text).")
    parser.add_argument("--mode", choices=VALID_MODES, default="shortest_distance",
                        help="Path query mode (default: shortest_distance).")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of allowed transfers.")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line(s), comma separated, e.g. 'Line 1'.")
    parser.add_argument("--check_data", action="store_true",
                        help="Run the data integrity check and exit.")
    args = parser.parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")
    return args


def parse_line_preference(text: str | None) -> list[str]:
    """Split a comma-separated line preference string into a list of line names."""
    if not text:
        return []
    return [part.strip() for part in text.split(",") if part.strip()]


def parse_query(text: str) -> tuple[str, str]:
    """Split a 'Starting Station; Ending Station' query into its two parts."""
    if text.count(";") != 1:
        raise QueryFormatError(INPUT_FORMAT_MESSAGE)
    start, end = (part.strip() for part in text.split(";"))
    if not start or not end:
        raise QueryFormatError(INPUT_FORMAT_MESSAGE)
    return start, end


def run_integrity_check(manager: SubwayDataManager) -> int:
    """Run the data integrity check, print the outcome and return an exit code."""
    issues = manager.check_integrity()
    if not issues:
        print("Data integrity check passed: no issues found.")
        return 0
    print(f"Data integrity check found {len(issues)} issue(s):")
    for index, issue in enumerate(issues, start=1):
        print(f"  {index}. {issue}")
    return 1


def answer_query(network: SubwayNetwork, text: str, config: PathfindingConfig, fmt: str,
                 output_file: str | None):
    """Process one query string and return the generated report."""
    start, end = parse_query(text)
    route = plan_route(network, start, end, config)
    return build_report(route, fmt, output_file)


def interactive_loop(network: SubwayNetwork, config: PathfindingConfig, fmt: str,
                     output_file: str | None) -> None:
    """Read queries from standard input until the user quits or input ends."""
    print("Enter a query in the form 'Starting Station; Ending Station'.")
    print("Type 'quit' to exit.")
    while True:
        try:
            raw = input("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break
        try:
            report = answer_query(network, text, config, fmt, output_file)
        except QueryFormatError as exc:
            print(f"Error: {exc}")
            continue
        except RouteError as exc:
            print(f"Error: {exc}")
            continue
        except ValueError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: never crash the interactive session
            print(f"Unexpected error while processing query: {exc}")
            continue

        print(report.content)
        if output_file:
            try:
                report.write(output_file)
                print(f"Result appended to {output_file}")
            except OSError as exc:
                print(f"Warning: could not write output file '{output_file}': {exc}")


def main(argv: Sequence[str] | None = None) -> int:
    """Program entry point. Returns the process exit code."""
    args = parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except (OSError, ValueError) as exc:
        print(f"Error: failed to load subway data from '{DATA_FILE_PATH}': {exc}")
        return 1

    manager = SubwayDataManager(data, DATA_FILE_PATH)

    if args.check_data:
        return run_integrity_check(manager)

    try:
        network = manager.build_network()
    except (KeyError, TypeError, ValueError) as exc:
        print(f"Error: failed to build subway network: {exc}")
        return 1

    preferred = parse_line_preference(args.line_preference)
    known_lines = set(network.known_lines())
    for line in preferred:
        if line not in known_lines:
            print(f"Warning: line preference '{line}' is not a known line.")

    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except ValueError as exc:
        print(f"Error: {exc}")
        return 2

    print("=" * 60)
    print("Beijing Subway Fare Calculation System")
    print(f"Stations: {network.station_count}  |  Mode: {args.mode}  |  Format: {args.format}")
    if args.max_transfers is not None:
        print(f"Maximum transfers: {args.max_transfers}")
    if preferred:
        print(f"Line preference: {', '.join(preferred)}")
    print("=" * 60)

    interactive_loop(network, config, args.format, args.output_file)
    print("Goodbye.")
    return 0
