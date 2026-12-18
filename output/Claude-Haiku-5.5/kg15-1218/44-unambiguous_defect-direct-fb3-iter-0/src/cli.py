"""Command-line interface for the Beijing Subway fare calculation system."""

from __future__ import annotations

import argparse
import re
import sys
from typing import List, Optional, Tuple

from data_checker import run_check
from data_loader import load_subway_data
from network import SubwayNetwork
from pathfinding import (
    MODE_SHORTEST_DISTANCE,
    MODES,
    PathfindingConfig,
    PathNotFoundError,
    find_route,
)
from report import format_json, format_text, write_output

QUIT_WORDS = {"q", "quit", "exit"}
SEPARATOR_PATTERN = re.compile(r"[;；,，]")
FORMAT_ERROR = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class QueryError(Exception):
    """A user-facing error raised while processing a query."""


def parse_query(text: str) -> Tuple[str, str]:
    """Split 'Starting Station; Ending Station' into two raw station names.

    Accepts ';', '；', ',' or '，' as separator.
    """
    parts = SEPARATOR_PATTERN.split(text)
    if len(parts) != 2:
        raise QueryError(FORMAT_ERROR)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise QueryError(FORMAT_ERROR)
    return start, end


def resolve_station(network: SubwayNetwork, raw: str, role: str) -> str:
    """Standardise a station name, raising a QueryError if it does not exist."""
    canonical = network.standardize_name(raw)
    if canonical is None:
        raise QueryError(
            f"{role} station '{raw}' does not exist, please check the station name"
        )
    return canonical


def parse_line_preference(value: Optional[str], network: SubwayNetwork) -> List[str]:
    """Parse the --line_preference value (comma-separated) into known line names."""
    if not value:
        return []
    known = network.line_names()
    result: List[str] = []
    for raw in value.split(","):
        raw = raw.strip()
        if not raw:
            continue
        match = next((line for line in known if line.lower() == raw.lower()), None)
        if match is None and raw.isdigit():
            match = next((line for line in known if line.lower() == f"line {raw}"), None)
        if match is None:
            raise QueryError(
                f"Unknown line '{raw}'. Known lines: {', '.join(known)}"
            )
        if match not in result:
            result.append(match)
    return result


def run_query(
    network: SubwayNetwork,
    text: str,
    config: PathfindingConfig,
    fmt: str,
) -> str:
    """Process one query string and return the formatted report.

    Raises:
        QueryError: For any input, station, path or report error.
    """
    raw_start, raw_end = parse_query(text)
    start = resolve_station(network, raw_start, "Starting")
    end = resolve_station(network, raw_end, "Ending")
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")

    try:
        result = find_route(network, start, end, config)
    except PathNotFoundError as exc:
        raise QueryError(str(exc)) from exc
    except (ValueError, KeyError, RuntimeError) as exc:
        raise QueryError(f"Path calculation failed: {exc}") from exc

    try:
        query_info = {
            "start": start,
            "end": end,
            "mode": config.mode,
            "max_transfers": config.max_transfers,
            "line_preference": list(config.preferred_lines),
        }
        if fmt == "json":
            return format_json(result, query_info)
        return format_text(result)
    except (ValueError, TypeError, KeyError) as exc:
        raise QueryError(f"Report generation failed: {exc}") from exc


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation and route planning system."
    )
    parser.add_argument("--output_file", default=None,
                        help="Append query results to this file.")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="Output format (default: text).")
    parser.add_argument("--mode", choices=list(MODES), default=MODE_SHORTEST_DISTANCE,
                        help="Path query mode (default: shortest_distance).")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of allowed transfers.")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line(s), comma-separated, e.g. 'Line 1'.")
    parser.add_argument("--check_data", action="store_true",
                        help="Run data integrity check and exit.")
    return parser


def interactive_loop(
    network: SubwayNetwork,
    config: PathfindingConfig,
    fmt: str,
    output_file: Optional[str],
) -> int:
    """Read queries from standard input until the user quits."""
    print("Beijing Subway fare calculator. Enter 'Starting Station; Ending Station'.")
    print("Type 'q' to quit.")
    while True:
        try:
            text = input("Query: ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = text.strip()
        if not text:
            continue
        if text.lower() in QUIT_WORDS:
            break
        try:
            output = run_query(network, text, config, fmt)
        except QueryError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            continue
        print(output)
        if output_file:
            try:
                write_output(output + "\n", output_file, append=True)
            except OSError as exc:
                print(f"Error: could not write output file: {exc}", file=sys.stderr)
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        network = SubwayNetwork(load_subway_data())
    except (OSError, ValueError, KeyError) as exc:
        print(f"Error: could not load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_check(network)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must not be negative")

    try:
        preferred = parse_line_preference(args.line_preference, network)
    except QueryError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    config = PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
    )
    try:
        config.validate()
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    return interactive_loop(network, config, args.format, args.output_file)
