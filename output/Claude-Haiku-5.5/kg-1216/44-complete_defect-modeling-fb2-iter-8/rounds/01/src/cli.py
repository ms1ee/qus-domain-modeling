"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import difflib
import sys
from typing import Callable, List, Optional, Tuple

from data_loader import DATA_FILE_PATH
from data_manager import DataManager
from fare_calculator import Sum_money
from models import Graph, Query
from pathfinding import (MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig,
                         ShortestPath)
from report import build_path, render_json, render_text, write_output

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_COMMANDS = {"quit", "exit", "q"}
ROLE_START = "Starting station"
ROLE_END = "Ending station"


class QueryError(Exception):
    """User-facing error raised while processing a query."""


def _normalize(name: str) -> str:
    """Normalize a station name for lenient matching (ignores case and spaces)."""
    return name.strip().replace(" ", "").lower()


def parse_max_transfers(value: str) -> int:
    """argparse type for --max_transfers: a non-negative integer."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer: '{value}'") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("--max_transfers must be non-negative")
    return number


def parse_line_preference(value: Optional[str]) -> List[str]:
    """Split a comma-separated --line_preference value into a list of line names."""
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (shortest path and fare query)."
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=parse_max_transfers, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), e.g. 'Line 1' or 'Line 1,Line 2'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser


class SubwayCLI:
    """Interactive query processor: parses input, computes routes and fares, renders results."""

    def __init__(self, graph: Graph, mode: str = MODE_SHORTEST_DISTANCE,
                 max_transfers: Optional[int] = None, preferred_lines: Optional[List[str]] = None,
                 output_format: str = "text", output_file: Optional[str] = None) -> None:
        self.graph = graph
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])
        self.output_format = output_format
        self.output_file = output_file
        self.station_names = graph.station_names()

    def parse_query_text(self, text: str) -> Tuple[str, str]:
        """Split 'Starting Station; Ending Station' into its two names."""
        parts = text.replace("\uff1b", ";").split(";")
        if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
            raise QueryError(INPUT_FORMAT_MESSAGE)
        return parts[0].strip(), parts[1].strip()

    def resolve_station(self, name: str, role: str) -> str:
        """Standardize a station name against the official station list."""
        if self.graph.has_station(name):
            return name
        key = _normalize(name)
        for official in self.station_names:
            if _normalize(official) == key:
                return official
        message = f"{role} '{name}' does not exist, please check the station name"
        suggestions = difflib.get_close_matches(name, self.station_names, n=3, cutoff=0.6)
        if suggestions:
            message += f". Did you mean: {', '.join(suggestions)}?"
        raise QueryError(message)

    def run_query(self, text: str) -> str:
        """Process one query string and return the rendered report."""
        start_raw, end_raw = self.parse_query_text(text)
        start = self.resolve_station(start_raw, ROLE_START)
        end = self.resolve_station(end_raw, ROLE_END)
        if start == end:
            raise QueryError("Starting station cannot be the same as the ending station")

        config = PathfindingConfig(self.mode, self.max_transfers, self.preferred_lines)
        try:
            search = ShortestPath(self.graph, self.graph.station_number(start), config)
            nodes, edges = search.path_with_edges(self.graph.station_number(end))
        except Exception as exc:  # defensive: unexpected search failure
            raise QueryError(f"path calculation failed: {exc}") from exc
        if not edges:
            raise QueryError(f"No route found between '{start}' and '{end}' under the current constraints")

        try:
            distance = sum(edge.distance for edge in edges)
            fare = Sum_money(distance)
        except (ValueError, TypeError) as exc:
            raise QueryError(f"fare calculation failed: {exc}") from exc

        path = build_path(self.graph, nodes, edges)
        query = Query(
            start_station=start,
            end_station=end,
            mode=self.mode,
            max_transfers=self.max_transfers,
            line_preference=", ".join(self.preferred_lines) if self.preferred_lines else None,
        )
        if self.output_format == "json":
            return render_json(query, path, fare)
        return render_text(query, path, fare)

    def handle_input(self, text: str) -> str:
        """Run a query and optionally export it; returns the text shown to the user."""
        rendered = self.run_query(text)
        if self.output_file:
            try:
                write_output(self.output_file, rendered, append=True)
            except OSError as exc:
                raise QueryError(f"could not write output file '{self.output_file}': {exc}") from exc
        return rendered

    def run_interactive(self, input_func: Callable[[str], str] = input) -> None:
        """Continuous query loop; ends on 'quit', 'exit', 'q', or end of input."""
        print("Beijing Subway fare calculator. Enter 'Starting Station; Ending Station'.")
        print("Type 'quit' to exit.")
        while True:
            try:
                line = input_func("Query> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            text = line.strip()
            if not text:
                continue
            if text.lower() in EXIT_COMMANDS:
                break
            try:
                print(self.handle_input(text))
            except QueryError as exc:
                print(f"Error: {exc}")
            except Exception as exc:  # keep the session alive on unexpected errors
                print(f"Unexpected error while processing query: {exc}")
            print()


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point. Returns a process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    manager = DataManager(DATA_FILE_PATH)
    try:
        manager.load()
    except (OSError, ValueError) as exc:
        print(f"Error: could not load subway data: {exc}")
        return 1

    if args.check_data:
        report = manager.check_integrity()
        print(report.render())
        return 0 if report.is_ok else 1

    graph = manager.build_graph()
    preferred = parse_line_preference(args.line_preference)
    known_lines = set(manager.line_names())
    for line in preferred:
        if line not in known_lines:
            print(f"Warning: line preference '{line}' is not a known subway line")

    cli = SubwayCLI(
        graph,
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
        output_format=args.format,
        output_file=args.output_file,
    )
    cli.run_interactive()
    return 0
