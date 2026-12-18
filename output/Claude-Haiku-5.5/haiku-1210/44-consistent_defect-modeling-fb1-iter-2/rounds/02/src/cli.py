"""Command-line interface for the Beijing Subway fare calculation system."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from typing import List, Optional, Sequence, Tuple

from data_loader import DATA_FILE_PATH, load_graph
from data_manager import check_integrity, resolve_station
from models import Graph, InputFormatError, Query, SubwayError
from pathfinding import VALID_MODES, PathfindingConfig, compute_route
from report_formatter import ReportFormatter, summarize_route

PROMPT = "Enter query as 'Starting Station; Ending Station' (type 'quit' to exit): "
FORMAT_HINT = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_WORDS = {"quit", "exit", "q"}


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (Dijkstra-based route planner)."
    )
    parser.add_argument("--output_file", default=None,
                        help="write the result of each query to this file")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default="comprehensive",
                        help="path query mode (default: comprehensive)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), e.g. 'Line 1' (comma-separated for several)")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    args = parser.parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be non-negative")
    return args


def parse_query_input(text: str) -> Tuple[str, str]:
    """Split 'Starting Station; Ending Station' into its two parts.

    A comma is accepted as an alternative separator.
    """
    if ";" in text:
        parts = text.split(";")
    elif "," in text:
        parts = text.split(",")
    else:
        raise InputFormatError(FORMAT_HINT)
    if len(parts) != 2:
        raise InputFormatError(FORMAT_HINT)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(FORMAT_HINT)
    return start, end


def parse_line_preference(value: Optional[str], graph: Graph) -> List[str]:
    """Convert the --line_preference argument into a list of line names."""
    if not value:
        return []
    lines = [part.strip() for part in value.split(",") if part.strip()]
    known = set(graph.lines())
    for line in lines:
        if line not in known:
            print(f"Warning: line '{line}' is not in the network data; it will not affect routing.")
    return lines


def run_check_data(graph: Graph) -> int:
    """Print the integrity report and return a process exit code."""
    report = check_integrity(graph)
    print(f"Stations: {graph.station_count}, connections: {graph.edge_count}, lines: {len(graph.lines())}")
    print("Integrity status: " + ("VALID" if report.is_valid else "INVALID"))
    for message in report.errors:
        print(f"  ERROR: {message}")
    for message in report.warnings:
        print(f"  WARNING: {message}")
    if not report.errors and not report.warnings:
        print("  No problems found.")
    return 0 if report.is_valid else 1


def answer_query(graph: Graph, text: str, config: PathfindingConfig, formatter: ReportFormatter) -> str:
    """Process one query string and return the rendered report."""
    raw_start, raw_end = parse_query_input(text)
    start, start_exact = resolve_station(graph, raw_start, "Starting station")
    end, end_exact = resolve_station(graph, raw_end, "Ending station")
    if start == end:
        raise SubwayError("Starting station cannot be the same as the ending station")
    if not start_exact:
        print(f"Note: '{raw_start}' matched to nearest station '{start}'.", file=sys.stderr)
    if not end_exact:
        print(f"Note: '{raw_end}' matched to nearest station '{end}'.", file=sys.stderr)

    route = compute_route(graph, start, end, config)
    try:
        summary = summarize_route(route)
    except (TypeError, ValueError) as exc:
        raise SubwayError(f"Fare calculation failed: {exc}") from exc

    query = Query(start_station=start, end_station=end, mode=config.mode, timestamp=datetime.now())
    return formatter.write(route, query, summary)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    args = parse_args(argv)

    try:
        graph = load_graph(DATA_FILE_PATH)
    except (OSError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_check_data(graph)

    preferred = parse_line_preference(args.line_preference, graph)
    try:
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                                   preferred_lines=preferred)
        formatter = ReportFormatter(format=args.format, output_file=args.output_file)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    print("Beijing Subway Fare Calculation System")
    print(f"Mode: {args.mode} | Max transfers: {args.max_transfers if args.max_transfers is not None else 'unlimited'}"
          f" | Preferred lines: {', '.join(preferred) if preferred else 'none'}")

    while True:
        try:
            text = input(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = text.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break
        try:
            output = answer_query(graph, text, config, formatter)
            print(output)
            if args.output_file:
                print(f"Result saved to {args.output_file}")
        except SubwayError as exc:
            print(f"Error: {exc}")
        except Exception as exc:  # keep the interactive session alive
            print(f"Unexpected error while processing query: {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
