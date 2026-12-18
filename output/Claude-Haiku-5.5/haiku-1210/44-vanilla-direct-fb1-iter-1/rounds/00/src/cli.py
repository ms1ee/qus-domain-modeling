"""Command-line interface of the Beijing Subway fare calculation system.

Run with ``python src/main.py`` (see ``--help`` for options). After each query
the program returns to the prompt, so several queries can be made in one run.
"""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional, Sequence, Tuple

from data_loader import DataLoadError
from data_manager import SubwayNetwork
from pathfinding import MODES
from route_planner import RouteError, RouteResult, plan_route
from visualizer import render_json, render_text, write_output

EXIT_COMMANDS = {"q", "quit", "exit"}
QUERY_PROMPT = "Enter query ('Starting Station; Ending Station', or 'q' to quit): "


class InputFormatError(ValueError):
    """Raised when a query does not follow the 'Start; End' format."""


def parse_query(text: str) -> Tuple[str, str]:
    """Split a query of the form ``Starting Station; Ending Station``.

    Raises:
        InputFormatError: If the separator is missing or a side is empty.
    """
    message = "Input format incorrect, please use 'Starting Station; Ending Station' format"
    parts = text.split(";")
    if len(parts) != 2:
        raise InputFormatError(message)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(message)
    return start, end


def parse_line_preference(value: Optional[str]) -> List[str]:
    """Split a comma-separated list of preferred lines."""
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation and route query system."
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="Write the result of the latest query to this file.",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format: 'text' (default) or 'json'.",
    )
    parser.add_argument(
        "--mode",
        choices=MODES,
        default="shortest_distance",
        help="Path query mode (default: shortest_distance).",
    )
    parser.add_argument(
        "--max_transfers",
        type=int,
        default=None,
        help="Maximum number of allowed transfers.",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help="Preferred line(s), comma-separated, e.g. 'Line 1' or 'Line 1,Line 2'.",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="Run the data integrity check and exit.",
    )
    args = parser.parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")
    return args


def _resolve_preferences(network: SubwayNetwork, value: Optional[str]) -> List[str]:
    resolved: List[str] = []
    for item in parse_line_preference(value):
        line = network.resolve_line(item)
        if line is None:
            raise ValueError(f"Line '{item}' does not exist, please check the line name")
        if line not in resolved:
            resolved.append(line)
    return resolved


def _execute_query(network: SubwayNetwork, query: str, args: argparse.Namespace, preferred: List[str]) -> bool:
    """Run one query, printing results or errors. Returns True on success."""
    try:
        start, end = parse_query(query)
    except InputFormatError as exc:
        print(exc)
        return False

    start_name = network.resolve_station(start)
    if start_name is None:
        print(f"Starting station '{start}' does not exist, please check the station name")
        return False
    end_name = network.resolve_station(end)
    if end_name is None:
        print(f"Ending station '{end}' does not exist, please check the station name")
        return False
    if start_name == end_name:
        print("Starting station cannot be the same as the ending station")
        return False

    try:
        result: RouteResult = plan_route(
            network,
            start_name,
            end_name,
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except RouteError as exc:
        print(f"Path calculation failed: {exc}")
        return False
    except Exception as exc:  # defensive: keep the interactive loop alive
        print(f"Unexpected error during path or fare calculation: {exc}")
        return False

    try:
        output = render_json(result) if args.format == "json" else render_text(result)
    except Exception as exc:
        print(f"Unexpected error while rendering the result: {exc}")
        return False

    print(output)
    if args.output_file:
        try:
            write_output(output, args.output_file)
            print(f"Result saved to {args.output_file}")
        except OSError as exc:
            print(f"Could not write output file: {exc}")
    return True


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    args = parse_args(argv)

    try:
        network = SubwayNetwork()
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        issues = network.check_integrity()
        if not issues:
            print("Data integrity check passed: no issues found.")
            return 0
        print(f"Data integrity check found {len(issues)} issue(s):")
        for issue in issues:
            print(f"  - {issue}")
        return 1

    try:
        preferred = _resolve_preferences(network, args.line_preference)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    print("Beijing Subway fare calculation system")
    print("Station names are case-insensitive; use 'Starting Station; Ending Station'.")
    while True:
        try:
            raw = input(QUERY_PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break
        _execute_query(network, text, args, preferred)
    return 0


if __name__ == "__main__":
    sys.exit(main())
