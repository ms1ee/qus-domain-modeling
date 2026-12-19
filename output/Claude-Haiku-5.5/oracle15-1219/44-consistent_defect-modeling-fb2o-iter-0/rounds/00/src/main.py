"""
Command-line entry point for the Beijing Subway fare calculation system.

Usage examples:
    python src/main.py
    python src/main.py --mode least_transfer --format json
    python src/main.py --max_transfers 2 --line_preference "Line 1" --output_file result.txt
    python src/main.py --check_data

Queries are entered as "Starting Station; Ending Station" (a comma may also be
used as the separator). Type 'quit' to exit. The program keeps accepting new
queries after each answer.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from datetime import datetime

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from data_loader import DATA_FILE_PATH, load_subway_data  # noqa: E402
from models import SubwayNetwork  # noqa: E402
from pathfinding import (  # noqa: E402
    MODE_SHORTEST_DISTANCE,
    VALID_MODES,
    PathfindingConfig,
    ShortestPath,
)
from report import build_route_info, format_json, format_text  # noqa: E402
from data_management import DataIntegrityChecker  # noqa: E402

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
QUIT_COMMANDS = ("quit", "exit", "q")


class QueryError(Exception):
    """Raised for user-facing query problems."""


def parse_query(text: str):
    """Split a query line into (start, end) station names."""
    stripped = text.strip()
    parts = [part.strip() for part in re.split(r"[;,\uff1b\uff0c]", stripped)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise QueryError(INPUT_FORMAT_MESSAGE)
    return parts[0], parts[1]


def resolve_station(network: SubwayNetwork, name: str, role: str) -> str:
    """Standardize a station name; fuzzy-match unknown names to the nearest station."""
    match = network.find_station(name)
    if match is None:
        raise QueryError(f"{role} station '{name}' does not exist, please check the station name")
    canonical, exact = match
    if not exact:
        print(f"Notice: '{name}' is not an official station name; using nearest match '{canonical}'.")
    return canonical


def run_query(network: SubwayNetwork, start_text: str, end_text: str, config: PathfindingConfig):
    """Validate a query, compute the route, and build its report data."""
    start = resolve_station(network, start_text, "Starting")
    end = resolve_station(network, end_text, "Ending")
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")

    source = network.number_of(start)
    target = network.number_of(end)
    try:
        path = ShortestPath(network.graph, source, config)
        nodes, edges = path.path_with_edges(target)
    except Exception as exc:  # defensive: any algorithm failure becomes a query error
        raise QueryError(f"path calculation failed: {exc}") from exc

    if not nodes or not edges:
        constraint = ""
        if config.max_transfers is not None:
            constraint = f" within {config.max_transfers} transfer(s)"
        raise QueryError(f"no route found from '{start}' to '{end}'{constraint}")

    try:
        info = build_route_info(network, nodes, edges)
    except Exception as exc:
        raise QueryError(f"fare calculation failed: {exc}") from exc

    query = {
        "start": start,
        "end": end,
        "mode": config.mode,
        "max_transfers": config.max_transfers,
        "line_preference": config.preferred_lines,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
    }
    return query, info


def write_output(path: str, content: str, append: bool) -> None:
    """Write (or append) rendered output to a file."""
    mode = "a" if append else "w"
    with open(path, mode, encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n")


def interactive_loop(network: SubwayNetwork, args, config: PathfindingConfig) -> None:
    """Run continuous query cycles until the user quits."""
    output_started = False
    print("Beijing Subway Fare Calculation System")
    print("Enter 'Starting Station; Ending Station' (type 'quit' to exit).")
    while True:
        try:
            line = input("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line.strip():
            continue
        if line.strip().lower() in QUIT_COMMANDS:
            break

        try:
            start_text, end_text = parse_query(line)
            query, info = run_query(network, start_text, end_text, config)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # last-resort guard so the session keeps running
            print(f"Unexpected error while processing query: {exc}")
            continue

        if args.format == "json":
            content = format_json(info, query)
        else:
            content = format_text(info, query)
        print(content)

        if args.output_file:
            try:
                write_output(args.output_file, content, append=output_started)
                output_started = True
                print(f"Result written to {args.output_file}")
            except OSError as exc:
                print(f"Error: could not write output file: {exc}")


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(description="Beijing Subway fare calculation system")
    parser.add_argument("--output_file", default=None, help="file to export query results to")
    parser.add_argument("--format", choices=["text", "json"], default="text", help="output format")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_SHORTEST_DISTANCE,
                        help="path query mode")
    parser.add_argument("--max_transfers", type=int, default=None, help="maximum allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. \"Line 1\" (comma separated for several)")
    parser.add_argument("--check_data", action="store_true", help="run data integrity check and exit")
    return parser


def main(argv=None) -> int:
    """Program entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        data = load_subway_data(DATA_FILE_PATH)
        network = SubwayNetwork(data)
    except (OSError, ValueError) as exc:
        print(f"Error: failed to load subway data from {DATA_FILE_PATH}: {exc}")
        return 1

    if args.check_data:
        checker = DataIntegrityChecker(data).run()
        print(checker.report())
        return 0 if checker.passed else 1

    preferred = []
    if args.line_preference:
        preferred = [part.strip() for part in args.line_preference.split(",") if part.strip()]
    try:
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers, preferred_lines=preferred)
    except ValueError as exc:
        parser.error(str(exc))
        return 2

    interactive_loop(network, args, config)
    return 0


if __name__ == "__main__":
    sys.exit(main())
