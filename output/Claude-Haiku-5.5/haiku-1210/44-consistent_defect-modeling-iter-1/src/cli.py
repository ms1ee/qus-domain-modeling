"""
Command-line interface for the Beijing Subway fare calculator.

Supports interactive continuous queries, input validation, multi-level error
handling and the command-line options --output_file, --format, --mode,
--max_transfers, --line_preference and --check_data.
"""

import argparse
import re
import sys
from datetime import datetime
from typing import List, Optional, Tuple

from models import CommandLineOptions, PathReport, Query
from pathfinding import VALID_MODES, PathfindingConfig, ShortestPath
from report import render_json, render_text, summarize_route, write_report
from subway_network import MATCH_THRESHOLD, SubwayNetwork

OUTPUT_FORMATS = ("text", "json")
INPUT_FORMAT_ERROR = "Input format incorrect, please use 'Starting Station; Ending Station' format"
QUIT_COMMANDS = ("quit", "exit", "q")
PROMPT = "Query ('Starting Station; Ending Station', or 'quit' to exit): "


class QueryError(Exception):
    """A user-facing error raised while processing a query."""


def parse_query(text: str) -> Tuple[str, str]:
    """Split 'Starting Station; Ending Station' (';', ',' or full-width variants)."""
    parts = re.split(r"[;,；，]", text)
    if len(parts) != 2:
        raise QueryError(INPUT_FORMAT_ERROR)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise QueryError(INPUT_FORMAT_ERROR)
    return start, end


def resolve_station_input(network: SubwayNetwork, raw: str, label: str) -> str:
    """Map user input to an official station name, reporting fuzzy matches."""
    try:
        official, kind, score = network.resolve_station(raw)
    except ValueError as exc:
        raise QueryError(str(exc)) from exc
    if kind == "nearest":
        if score < MATCH_THRESHOLD:
            raise QueryError(f"{label} station '{raw}' does not exist, please check the station name")
        print(f"Notice: {label.lower()} station '{raw}' is not an official name; "
              f"matched to nearest station '{official}'.")
    return official


def parse_line_preference(network: SubwayNetwork, text: Optional[str]) -> List[str]:
    """Parse --line_preference (comma-separated, e.g. 'Line 1' or '1')."""
    if not text:
        return []
    known = network.get_line_names()
    result: List[str] = []
    for item in text.split(","):
        item = item.strip()
        if not item:
            continue
        match = None
        for line in known:
            if line.lower() == item.lower():
                match = line
                break
        if match is None and item.isdigit() and f"Line {item}" in known:
            match = f"Line {item}"
        if match is None:
            print(f"Warning: unknown line '{item}' in --line_preference is ignored.")
        elif match not in result:
            result.append(match)
    return result


class QueryProcessor:
    """Executes a single query: validation, path search, summary and rendering."""

    def __init__(self, network: SubwayNetwork, options: CommandLineOptions,
                 preferred_lines: List[str]):
        self.network = network
        self.options = options
        self.preferred_lines = preferred_lines

    def run(self, text: str) -> Tuple[Query, str]:
        """Process one query string and return (query, rendered content)."""
        start_raw, end_raw = parse_query(text)
        start = resolve_station_input(self.network, start_raw, "Starting")
        end = resolve_station_input(self.network, end_raw, "Ending")
        if start == end:
            raise QueryError("Starting station cannot be the same as the ending station")

        try:
            config = PathfindingConfig(mode=self.options.mode,
                                       max_transfers=self.options.max_transfers,
                                       preferred_lines=self.preferred_lines)
            source = self.network.get_station_number(start)
            target = self.network.get_station_number(end)
            search = ShortestPath(self.network.graph, source, config)
        except Exception as exc:
            raise QueryError(f"Path calculation failed: {exc}") from exc

        if not search.has_path_to(target):
            raise QueryError("No route found between the stations under the current constraints "
                             "(check --max_transfers and --line_preference)")

        nodes, edges = search.path_with_edges(target)
        try:
            route = summarize_route(nodes, edges, self.network.number_to_station, self.options.mode)
        except Exception as exc:
            raise QueryError(f"Fare calculation failed: {exc}") from exc

        query = Query(start_station_name=start, end_station_name=end, timestamp=datetime.now())
        if self.options.format == "json":
            content = render_json(query, route)
        else:
            content = render_text(query, route)
        return query, content


def run_interactive(network: SubwayNetwork, options: CommandLineOptions,
                    preferred_lines: List[str], input_func=input) -> int:
    """Run the continuous query loop until the user quits or input ends."""
    processor = QueryProcessor(network, options, preferred_lines)
    print("Beijing Subway Fare Calculator")
    print("Enter queries as 'Starting Station; Ending Station'. Type 'quit' to exit.")

    while True:
        try:
            text = input_func(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        stripped = text.strip()
        if not stripped:
            continue
        if stripped.lower() in QUIT_COMMANDS:
            break

        try:
            _, content = processor.run(stripped)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # last-resort guard so the session survives
            print(f"Unexpected error while processing query: {exc}")
            continue

        if options.output_file:
            try:
                report: PathReport = write_report(content, options.output_file, options.format)
            except OSError as exc:
                print(f"Error: could not write output file: {exc}")
                continue
            print(f"Result written to {report.output_file_path}")
        else:
            print(content)

    print("Goodbye.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI).")
    parser.add_argument("--output_file", default=None,
                        help="write query results to this file instead of the console")
    parser.add_argument("--format", default="text", choices=OUTPUT_FORMATS,
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", default="shortest_distance", choices=VALID_MODES,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), comma-separated, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        network = SubwayNetwork()
    except Exception as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = network.check_integrity()
        print("Data integrity check: " + ("PASSED" if report.passed else "FAILED"))
        for issue in report.issues:
            print(f"  - {issue}")
        if not report.issues:
            print("  No issues found.")
        return 0 if report.passed else 1

    preferred = parse_line_preference(network, args.line_preference)
    options = CommandLineOptions(
        output_file=args.output_file,
        format=args.format,
        mode=args.mode,
        max_transfers=args.max_transfers,
        line_preference=args.line_preference,
        check_data=args.check_data,
    )
    return run_interactive(network, options, preferred)
