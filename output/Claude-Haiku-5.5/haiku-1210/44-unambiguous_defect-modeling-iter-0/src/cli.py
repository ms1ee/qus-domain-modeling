"""Command-line interface for the Beijing Subway fare calculation system.

Usage examples:
    python src/cli.py
    python src/cli.py --format json --mode least_transfer
    python src/cli.py --max_transfers 2 --line_preference "Line 1"
    python src/cli.py --output_file result.txt
    python src/cli.py --check_data
"""

import argparse
import re
import sys
from typing import List, Optional, Sequence, Tuple

import report
from data_loader import DATA_FILE_PATH, DataLoadError
from data_manager import DataManager
from fare_calculator import Sum_money, calculate_estimated_time
from models import Graph
from pathfinding import (DEFAULT_MODE, VALID_MODES, PathfindingConfig,
                         PathfindingError, PathNotFoundError, compute_path)

SEPARATOR_PATTERN = re.compile(r"[;；,，]")
EXIT_COMMANDS = ("quit", "exit", "q")
FORMAT_CHOICES = ("text", "json")
FORMAT_ERROR = ("Input format incorrect, please use "
                "'Starting Station; Ending Station' format")


class InputError(Exception):
    """Raised for invalid user input (format, unknown station, logic errors)."""


def _non_negative_int(value: str) -> int:
    """argparse type helper: accept integers >= 0."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: '{value}'") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value must be a non-negative integer")
    return number


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI).")
    parser.add_argument("--output_file", default=None,
                        help="export query results to this file (text: appended, "
                             "json: one JSON document per line)")
    parser.add_argument("--format", choices=FORMAT_CHOICES, default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=DEFAULT_MODE,
                        help="path query mode (default: comprehensive)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line, e.g. \"Line 1\"")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser.parse_args(argv)


def normalize_text(text: str) -> str:
    """Collapse whitespace (including full-width spaces) and strip the ends."""
    return " ".join(text.replace("\u3000", " ").split())


def _match_key(text: str) -> str:
    """Key used for case- and space-insensitive name matching."""
    return re.sub(r"\s+", "", text).lower()


def resolve_station(graph: Graph, raw: str, role: str) -> str:
    """Standardize a station name and verify that it exists.

    Matching is case- and whitespace-insensitive, and tolerates a trailing
    '站' (station) suffix.

    Args:
        graph: The subway network.
        raw: The name typed by the user.
        role: 'Starting' or 'Ending', used in error messages.

    Returns:
        The official station name.

    Raises:
        InputError: if the station cannot be found.
    """
    cleaned = normalize_text(raw)
    if not cleaned:
        raise InputError(f"{role} station name is empty, please enter a station name")
    if graph.has_station(cleaned):
        return cleaned
    index = {_match_key(name): name for name in graph.station_names()}
    candidates = [_match_key(cleaned)]
    if cleaned.endswith("站"):
        candidates.append(_match_key(cleaned[:-1]))
    else:
        candidates.append(_match_key(cleaned + "站"))
    for candidate in candidates:
        if candidate in index:
            return index[candidate]
    raise InputError(f"{role} station '{cleaned}' does not exist, "
                     "please check the station name")


def resolve_line(graph: Graph, raw: Optional[str]) -> Optional[str]:
    """Standardize a line name against the lines present in the network."""
    if raw is None:
        return None
    cleaned = normalize_text(raw)
    if not cleaned:
        return None
    index = {_match_key(line): line for line in graph.all_lines()}
    key = _match_key(cleaned)
    if key in index:
        return index[key]
    raise InputError(f"Line '{cleaned}' does not exist, please check the line name")


def parse_query(text: str, graph: Graph) -> Tuple[str, str]:
    """Parse and validate a 'Starting Station; Ending Station' input line."""
    parts = [part.strip() for part in SEPARATOR_PATTERN.split(text)]
    if len(parts) != 2 or not all(parts):
        raise InputError(FORMAT_ERROR)
    start = resolve_station(graph, parts[0], "Starting")
    end = resolve_station(graph, parts[1], "Ending")
    if start == end:
        raise InputError("Starting station cannot be the same as the ending station")
    return start, end


def run_query(graph: Graph, start: str, end: str, mode: str,
              max_transfers: Optional[int], preferred_lines: List[str],
              output_format: str) -> Tuple[str, dict]:
    """Execute one path + fare query.

    Returns:
        A tuple (rendered text or JSON string, structured report dictionary).

    Raises:
        PathNotFoundError / PathfindingError: path computation problems.
        RuntimeError: fare calculation problems.
    """
    config = PathfindingConfig(mode=mode, max_transfers=max_transfers,
                               preferred_lines=preferred_lines)
    result = compute_path(graph, start, end, config)
    try:
        fare = Sum_money(result.total_distance_m)
        minutes = calculate_estimated_time(result.total_distance_m, result.transfer_count)
    except (TypeError, ValueError) as exc:
        raise RuntimeError(f"Fare calculation failed: {exc}") from exc

    query = {
        "start": start,
        "end": end,
        "mode": mode,
        "max_transfers": max_transfers,
        "line_preference": preferred_lines[0] if preferred_lines else None,
    }
    data = report.build_report_data(query, result, fare, minutes)
    if output_format == "json":
        return report.format_json(data), data
    return report.format_text(data), data


class ResultWriter:
    """Exports query results to a file; the first write truncates the file."""

    def __init__(self, path: Optional[str]) -> None:
        self.path = path
        self._written = False

    def write(self, content: str) -> None:
        if not self.path:
            return
        mode = "a" if self._written else "w"
        try:
            with open(self.path, mode, encoding="utf-8") as handle:
                handle.write(content + "\n")
            self._written = True
            print(f"Result exported to {self.path}")
        except OSError as exc:
            print(f"Error: cannot write output file '{self.path}': {exc}",
                  file=sys.stderr)


def run_check_data(manager: DataManager) -> int:
    """Run the integrity check, print the report, and return an exit code."""
    result = manager.check_integrity()
    print(result.format())
    return 0 if result.passed else 1


def run_interactive(graph: Graph, args: argparse.Namespace,
                    preferred_lines: List[str]) -> int:
    """Continuous query loop. Returns the process exit code."""
    writer = ResultWriter(args.output_file)
    print("=" * 52)
    print("Beijing Subway Fare Calculation System")
    print("=" * 52)
    print(f"Mode: {args.mode} | Format: {args.format} | "
          f"Max transfers: "
          f"{'unlimited' if args.max_transfers is None else args.max_transfers}")
    print("Enter a query as 'Starting Station; Ending Station'.")
    print("Type 'quit' to exit.")

    while True:
        try:
            line = input("\nQuery> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = line.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break
        try:
            start, end = parse_query(text, graph)
            content, _ = run_query(graph, start, end, args.mode, args.max_transfers,
                                   preferred_lines, args.format)
        except InputError as exc:
            print(f"Error: {exc}")
            continue
        except PathNotFoundError as exc:
            print(f"Error: {exc}")
            continue
        except PathfindingError as exc:
            print(f"Path calculation error: {exc}")
            continue
        except RuntimeError as exc:
            print(f"Fare calculation error: {exc}")
            continue
        except Exception as exc:  # Last-resort guard keeps the session alive.
            print(f"Unexpected error while processing query: {exc}")
            continue
        print(content)
        writer.write(content)
    print("Goodbye.")
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    args = parse_args(argv)

    try:
        manager = DataManager(source_file=DATA_FILE_PATH)
    except DataLoadError as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_check_data(manager)

    graph = manager.graph
    try:
        line = resolve_line(graph, args.line_preference)
    except InputError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    preferred_lines = [line] if line else []

    try:
        return run_interactive(graph, args, preferred_lines)
    except KeyboardInterrupt:
        print()
        return 130


if __name__ == "__main__":
    sys.exit(main())
