"""
Command-line interface for the Beijing Subway fare calculation system.

Usage examples (run from any directory):

    python src/cli.py
    python src/cli.py --mode least_transfer --max_transfers 2
    python src/cli.py --query "Xizhimen; Dongzhimen" --format json
    python src/cli.py --query "Xizhimen; Dongzhimen" --output_file result.txt
    python src/cli.py --check_data

Interactive input uses the form "Starting Station; Ending Station".
"""

import argparse
import difflib
import json
import os
import re
import sys
from typing import Callable, List, Optional, Tuple

# Make sibling top-level modules importable regardless of the working directory.
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from data_loader import DATA_FILE_PATH  # noqa: E402
from data_manager import DataManager  # noqa: E402
from pathfinding import (  # noqa: E402
    DEFAULT_MODE,
    VALID_MODES,
    PathfindingConfig,
    PathNotFoundError,
    ShortestPath,
)
from report import RouteResult, build_route_result, format_result  # noqa: E402

EXIT_WORDS = {"quit", "exit", "q"}
SEPARATOR_RE = re.compile(r"\s*[;,\uff0c\uff1b]\s*")
FORMAT_ERROR_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class QueryError(Exception):
    """User-facing error raised while processing a query."""


class InputFormatError(QueryError):
    """The query text does not follow the 'Start; End' format."""


class StationNotFoundError(QueryError):
    """A station name does not exist in the network."""


class LogicError(QueryError):
    """A logically invalid query, e.g. identical start and end stations."""


def non_negative_int(value: str) -> int:
    """argparse type: parse a non-negative integer."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: '{value}'") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value must be non-negative")
    return number


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (Dijkstra-based route search)."
    )
    parser.add_argument(
        "--output_file", default=None,
        help="Export query results to this file (each query overwrites the file).",
    )
    parser.add_argument(
        "--format", dest="format", choices=("text", "json"), default="text",
        help="Output format: text or json (default: text).",
    )
    parser.add_argument(
        "--mode", choices=VALID_MODES, default=DEFAULT_MODE,
        help="Path query mode: shortest_distance, least_transfer or comprehensive (default: comprehensive).",
    )
    parser.add_argument(
        "--max_transfers", type=non_negative_int, default=None,
        help="Maximum number of transfers allowed (default: unlimited).",
    )
    parser.add_argument(
        "--line_preference", default=None,
        help="Preferred line, e.g. 'Line 1'. Segments on other lines are penalised.",
    )
    parser.add_argument(
        "--check_data", action="store_true",
        help="Run the data integrity check and exit.",
    )
    parser.add_argument(
        "--query", default=None,
        help="Run a single query non-interactively, e.g. 'Start; End'.",
    )
    return parser.parse_args(argv)


def parse_query_input(text: str) -> Tuple[str, str]:
    """
    Split a 'Starting Station; Ending Station' input string.

    Accepts ';' as the primary separator; ',' and full-width separators are also accepted.

    Raises:
        InputFormatError: If the text does not contain exactly two non-empty parts.
    """
    parts = SEPARATOR_RE.split(text.strip())
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise InputFormatError(FORMAT_ERROR_MESSAGE)
    return parts[0].strip(), parts[1].strip()


def _suggest(dm: DataManager, raw: str) -> str:
    """Return a 'Did you mean' hint based on close station names."""
    matches = difflib.get_close_matches(raw, dm.station_names(), n=3, cutoff=0.6)
    if matches:
        return f". Did you mean: {', '.join(matches)}?"
    return ""


def resolve_stations(dm: DataManager, start_raw: str, end_raw: str) -> Tuple[str, str]:
    """
    Standardize and validate the two station names.

    Raises:
        StationNotFoundError: If a station does not exist.
        LogicError: If start and end are the same station.
    """
    start = dm.resolve_station(start_raw)
    if start is None:
        raise StationNotFoundError(
            f"Starting station '{start_raw}' does not exist, please check the station name"
            f"{_suggest(dm, start_raw)}"
        )
    end = dm.resolve_station(end_raw)
    if end is None:
        raise StationNotFoundError(
            f"Ending station '{end_raw}' does not exist, please check the station name"
            f"{_suggest(dm, end_raw)}"
        )
    if start == end:
        raise LogicError("Starting station cannot be the same as the ending station")
    return start, end


def compute_route(dm: DataManager, start: str, end: str, config: PathfindingConfig) -> RouteResult:
    """
    Compute the route between two validated stations and assemble the result.

    Raises:
        QueryError: If no path exists or the fare/summary computation fails.
    """
    source = dm.station_to_number[start]
    target = dm.station_to_number[end]
    try:
        sp = ShortestPath(dm.graph, source, config)
        nodes, edges = sp.path_with_edges(target)
    except PathNotFoundError as exc:
        raise QueryError(
            f"No route found between '{start}' and '{end}' under the given constraints"
        ) from exc
    except ValueError as exc:
        raise QueryError(f"Path calculation failed: {exc}") from exc

    names = [dm.number_to_station[n] for n in nodes]
    query = {
        "start": start,
        "end": end,
        "mode": config.mode,
        "max_transfers": config.max_transfers,
        "line_preference": ", ".join(config.preferred_lines) if config.preferred_lines else None,
    }
    try:
        return build_route_result(names, edges, query)
    except (ValueError, TypeError) as exc:
        raise QueryError(f"Fare calculation failed: {exc}") from exc


def write_output(path: str, content: str) -> None:
    """Write query output to a file (UTF-8)."""
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)
        fh.write("\n")


def run_query(dm: DataManager, text: str, config: PathfindingConfig,
              output_file: Optional[str], fmt: str) -> bool:
    """
    Process one query string end-to-end: validate, compute, print and optionally export.

    Returns:
        True on success, False if an error was reported.
    """
    try:
        start_raw, end_raw = parse_query_input(text)
        start, end = resolve_stations(dm, start_raw, end_raw)
        result = compute_route(dm, start, end, config)
        content = format_result(result, fmt)
    except QueryError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return False
    except Exception as exc:  # defensive: never crash the interactive session
        print(f"Error: unexpected failure while processing query: {exc}", file=sys.stderr)
        return False

    print(content)
    if output_file:
        try:
            write_output(output_file, content)
            print(f"Result exported to {output_file}")
        except OSError as exc:
            print(f"Error: could not write output file '{output_file}': {exc}", file=sys.stderr)
            return False
    return True


def run_data_check(dm: DataManager) -> int:
    """Execute the integrity check, print the findings and return an exit code."""
    passed, issues = dm.check_data()
    print("Data integrity check")
    print(f"  Stations: {len(dm.station_to_number)}, connections: "
          f"{dm.graph.edge_count}, lines: {len(dm.line_names())}")
    if dm.skipped_connections:
        print(f"  Skipped connections during load: {len(dm.skipped_connections)}")
    for issue in issues:
        print(f"  - {issue}")
    print("Result: PASSED" if passed else f"Result: FAILED ({len(issues)} issue(s))")
    return 0 if passed else 1


def build_config(args: argparse.Namespace, dm: DataManager) -> PathfindingConfig:
    """Build a PathfindingConfig from parsed arguments, warning about unknown lines."""
    preferred: List[str] = []
    if args.line_preference:
        resolved = dm.resolve_line(args.line_preference)
        if resolved is None:
            print(f"Warning: line '{args.line_preference}' is not a known line; "
                  f"it will be used as given.", file=sys.stderr)
            resolved = args.line_preference.strip()
        preferred.append(resolved)
    return PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
    )


def interactive_loop(dm: DataManager, config: PathfindingConfig,
                     output_file: Optional[str], fmt: str,
                     reader: Callable[[str], str] = input) -> int:
    """Run the continuous query loop until the user quits or input ends."""
    print("Beijing Subway fare calculator")
    print("Enter a query as 'Starting Station; Ending Station' (type 'quit' to exit).")
    while True:
        try:
            raw = reader("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break
        run_query(dm, text, config, output_file, fmt)
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    args = parse_args(argv)

    try:
        dm = DataManager(DATA_FILE_PATH)
    except (OSError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_data_check(dm)

    config = build_config(args, dm)
    try:
        config.validate()
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if args.query is not None:
        ok = run_query(dm, args.query, config, args.output_file, args.format)
        return 0 if ok else 1

    return interactive_loop(dm, config, args.output_file, args.format)


if __name__ == "__main__":
    sys.exit(main())
