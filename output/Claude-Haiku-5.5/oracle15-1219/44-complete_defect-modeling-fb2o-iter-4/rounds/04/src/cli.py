"""Command-line interface for the Beijing Subway fare calculation system.

Usage examples:
  python main.py
  python main.py --mode least_transfer --format json
  python main.py --max_transfers 1 --line_preference "Line 1" --output_file out.txt
  python main.py --check_data
"""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional, Tuple

from data_checker import check_data
from data_loader import build_graph, load_subway_data, resolve_station_name
from models import Graph, Query, normalize_line
from pathfinding import VALID_MODES, PathfindingConfig, PathNotFoundError, find_route
from report import build_report, export_report

INPUT_FORMAT_ERROR = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_COMMANDS = ("quit", "exit", "q")


class QueryError(Exception):
    """A user-facing error raised while processing a query."""


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI)."
    )
    parser.add_argument("--output_file", default=None,
                        help="write query results to this file instead of the console")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    args = parser.parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must not be negative")
    return args


def parse_query_text(text: str) -> Tuple[str, str]:
    """Split 'Starting Station; Ending Station' into its two raw names."""
    normalized = text.replace("\uff1b", ";")  # accept full-width semicolon too
    parts = normalized.split(";")
    if len(parts) != 2:
        raise QueryError(INPUT_FORMAT_ERROR)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise QueryError(INPUT_FORMAT_ERROR)
    return start, end


def standardize_stations(graph: Graph, raw_start: str, raw_end: str) -> Tuple[str, str]:
    """Map raw station names to official names and apply logical validation."""
    known = list(graph.station_to_number.keys())
    start = resolve_station_name(known, raw_start)
    if start is None:
        raise QueryError(
            f"Starting station '{raw_start}' does not exist, please check the station name"
        )
    end = resolve_station_name(known, raw_end)
    if end is None:
        raise QueryError(
            f"Ending station '{raw_end}' does not exist, please check the station name"
        )
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")
    return start, end


def build_config(args: argparse.Namespace) -> PathfindingConfig:
    """Create a PathfindingConfig from the parsed arguments."""
    preferred = [args.line_preference] if args.line_preference else []
    return PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
    )


def execute_query(graph: Graph, args: argparse.Namespace, text: str) -> str:
    """Run one query end to end and return the rendered report.

    Raises QueryError with a user-facing message on any failure.
    """
    raw_start, raw_end = parse_query_text(text)
    start, end = standardize_stations(graph, raw_start, raw_end)
    config = build_config(args)

    try:
        route = find_route(graph, start, end, config)
    except PathNotFoundError as exc:
        raise QueryError(str(exc)) from exc
    except (ValueError, KeyError) as exc:
        raise QueryError(f"Path calculation failed: {exc}") from exc
    except Exception as exc:  # defensive: unexpected path calculation error
        raise QueryError(f"Path calculation error: {exc}") from exc

    query = Query(
        start_station=start,
        end_station=end,
        mode=config.mode,
        max_transfers=config.max_transfers,
        line_preference=args.line_preference,
    )
    try:
        return build_report(route, query, args.format)
    except Exception as exc:  # defensive: fare or report generation error
        raise QueryError(f"Fare calculation or report generation failed: {exc}") from exc


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    args = parse_args(argv)

    try:
        data = load_subway_data()
    except (OSError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = check_data(data)
        print(report.format())
        return 0 if report.is_valid else 1

    try:
        graph = build_graph(data)
    except (KeyError, TypeError, ValueError) as exc:
        print(f"Error: failed to build subway network: {exc}", file=sys.stderr)
        return 1

    if args.line_preference:
        known_lines = {normalize_line(line) for line in graph.line_names()}
        if normalize_line(args.line_preference) not in known_lines:
            print(f"Warning: line '{args.line_preference}' is not a known line; preference ignored.")

    print("Beijing Subway Fare Calculation System")
    print(f"Mode: {args.mode} | Format: {args.format}"
          + (f" | Output file: {args.output_file}" if args.output_file else ""))
    print("Enter a query as 'Starting Station; Ending Station' ('quit' to exit).")

    while True:
        try:
            text = input("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = text.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break

        try:
            content = execute_query(graph, args, text)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue

        if args.output_file:
            try:
                path = export_report(content, args.output_file)
            except OSError as exc:
                print(f"Error: could not write output file: {exc}")
                continue
            print(f"Result saved to {path}")
        else:
            print(content)

    print("Goodbye.")
    return 0
