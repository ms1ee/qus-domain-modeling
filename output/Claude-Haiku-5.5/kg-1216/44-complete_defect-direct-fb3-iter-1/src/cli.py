"""Command-line interface for the Beijing Subway fare calculation system."""
from __future__ import annotations

import argparse
from typing import Callable, Iterable, List, Optional, Sequence

from data_loader import DataLoadError, build_network, load_subway_data
from data_manager import check_integrity
from models import SubwayNetwork
from pathfinding import (
    MODE_SHORTEST_DISTANCE,
    VALID_MODES,
    PathfindingConfig,
)
from route_service import QueryError, run_query
from visualizer import format_report, write_report

PROMPT = "Enter query as 'Starting Station; Ending Station' (or 'q' to quit): "
EXIT_WORDS = ("q", "quit", "exit")


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (shortest path and fare query)."
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="Export each query result to this file (the file holds the latest result).",
    )
    parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="Output format: 'text' (default) or 'json'.",
    )
    parser.add_argument(
        "--mode",
        choices=list(VALID_MODES),
        default=MODE_SHORTEST_DISTANCE,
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
        help="Preferred line(s), e.g. 'Line 1'. Separate multiple lines with commas.",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="Run the data integrity check and exit.",
    )
    return parser


def parse_line_preference(value: Optional[str]) -> List[str]:
    """Split a comma-separated line preference string into a list of line names."""
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def run_data_check(data: dict, out: Callable[..., None] = print) -> int:
    """Run the integrity check, print the findings and return an exit code."""
    errors, warnings = check_integrity(data)
    for message in warnings:
        out(f"WARNING: {message}")
    for message in errors:
        out(f"ERROR: {message}")
    if errors:
        out(f"Data integrity check failed with {len(errors)} error(s) and {len(warnings)} warning(s).")
        return 1
    if warnings:
        out(f"Data integrity check passed with {len(warnings)} warning(s).")
    else:
        out("Data integrity check passed.")
    return 0


def query_loop(
    network: SubwayNetwork,
    config: PathfindingConfig,
    fmt: str = "text",
    output_file: Optional[str] = None,
    input_func: Callable[[str], str] = input,
    out: Callable[..., None] = print,
) -> int:
    """Run the continuous query loop until the user quits.

    Returns:
        Exit code (0 for normal termination).
    """
    while True:
        try:
            text = input_func(PROMPT)
        except EOFError:
            out("")
            break
        except KeyboardInterrupt:
            out("")
            break

        stripped = (text or "").strip()
        if not stripped:
            continue
        if stripped.lower() in EXIT_WORDS:
            break

        try:
            result = run_query(network, stripped, config)
            report = format_report(result, fmt)
        except QueryError as exc:
            out(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: keep the session alive
            out(f"Unexpected error while calculating the route: {exc}")
            continue

        if output_file:
            try:
                write_report(report, output_file)
                out(f"Result exported to {output_file}")
            except OSError as exc:
                out(f"Error: could not write output file '{output_file}': {exc}")
        out(report)
        out("")
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be non-negative")

    try:
        data = load_subway_data()
    except DataLoadError as exc:
        print(f"Error: {exc}")
        return 1

    if args.check_data:
        return run_data_check(data)

    try:
        network = build_network(data)
    except DataLoadError as exc:
        print(f"Error: {exc}")
        return 1

    config = PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=parse_line_preference(args.line_preference),
    )
    try:
        config.validate()
    except ValueError as exc:
        parser.error(str(exc))

    if config.preferred_lines:
        known = set(network.line_names())
        for line in config.preferred_lines:
            if line not in known:
                print(f"Warning: preferred line {line!r} is not in the network data")

    print("Beijing Subway Fare Calculation System")
    print("Input format: Starting Station; Ending Station")
    return query_loop(network, config, fmt=args.format, output_file=args.output_file)
