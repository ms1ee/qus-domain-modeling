"""Command-line interface for the Beijing Subway fare calculation system."""

from __future__ import annotations

import argparse
import sys
from typing import Callable, List, Optional

from src.data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from src.data_manager import run_integrity_check
from src.models import SubwayNetwork
from src.pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig
from src.report import FORMAT_JSON, FORMAT_TEXT, export_result, write_result
from src.route_service import QueryError, run_query

EXIT_COMMANDS = ("quit", "exit", "q")
PROMPT = "Enter query ('Starting Station; Ending Station', or 'quit' to exit): "


def build_parser() -> argparse.ArgumentParser:
    """Create the argument parser."""
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Beijing Subway fare calculation system (Dijkstra-based route planner).",
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", dest="format", choices=(FORMAT_TEXT, FORMAT_JSON),
                        default=FORMAT_TEXT, help="output format (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser


def build_config(args: argparse.Namespace) -> PathfindingConfig:
    """Build a PathfindingConfig from parsed arguments.

    Raises:
        ValueError: If an argument value is invalid.
    """
    if args.max_transfers is not None and args.max_transfers < 0:
        raise ValueError("--max_transfers must be a non-negative integer")
    preferred: List[str] = []
    if args.line_preference:
        preferred = [args.line_preference.strip()]
    return PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
    )


def run_interactive(
    network: SubwayNetwork,
    config: PathfindingConfig,
    fmt: str,
    output_file: Optional[str],
    input_func: Callable[[str], str] = input,
) -> int:
    """Run the continuous query loop until the user quits or input ends."""
    print("Beijing Subway fare query system. Type 'quit' to exit.")
    while True:
        try:
            raw = input_func(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break

        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break

        try:
            result = run_query(network, text, config)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # last-resort protection for continuous use
            print(f"Error: unexpected failure while processing query: {exc}")
            continue

        try:
            rendered = export_result(result, fmt)
        except ValueError as exc:
            print(f"Error: {exc}")
            continue

        print(rendered)
        if output_file:
            try:
                write_result(output_file, rendered)
            except OSError as exc:
                print(f"Warning: could not write to '{output_file}': {exc}")
    return 0


def main(argv: Optional[List[str]] = None, input_func: Callable[[str], str] = input) -> int:
    """CLI entry point. Returns a process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        network = SubwayNetwork.from_data(data)
    except (KeyError, TypeError, ValueError) as exc:
        print(f"Error: failed to build subway network: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = run_integrity_check(data, network)
        print(report.to_text())
        return 0 if report.ok else 1

    try:
        config = build_config(args)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if config.preferred_lines and config.preferred_lines[0] not in network.all_lines():
        print(f"Warning: line preference '{config.preferred_lines[0]}' is not a known line")

    return run_interactive(network, config, args.format, args.output_file, input_func)
