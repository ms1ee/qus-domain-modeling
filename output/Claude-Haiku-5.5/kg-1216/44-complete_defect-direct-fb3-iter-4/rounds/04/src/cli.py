"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import re
import sys

from data_loader import DataLoadError, build_network, collect_line_names, load_subway_data
from data_manager import DataManager
from fare_calculator import FareCalculationError
from path_report import build_summary, export_report, render
from pathfinding import MODES, MODE_SHORTEST_DISTANCE, PathfindingConfig, PathNotFoundError, ShortestPath

PROMPT = "Enter query as 'Starting Station; Ending Station' (or 'quit' to exit): "
FORMAT_ERROR = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_COMMANDS = {"quit", "exit", "q"}


class InputError(Exception):
    """Raised for invalid user input."""


def build_arg_parser():
    """Create the argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (Dijkstra-based route planning)."
    )
    parser.add_argument("--output_file", default=None,
                        help="Append query results to this file.")
    parser.add_argument("--format", dest="output_format", choices=("text", "json"), default="text",
                        help="Output format: text or json (default: text).")
    parser.add_argument("--mode", choices=MODES, default=MODE_SHORTEST_DISTANCE,
                        help="Path query mode (default: shortest_distance).")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of transfers allowed.")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line(s), e.g. 'Line 1' or 'Line 1,Line 2'.")
    parser.add_argument("--check_data", action="store_true",
                        help="Run the data integrity check and exit.")
    return parser


def parse_args(argv=None):
    """Parse command-line arguments."""
    return build_arg_parser().parse_args(argv)


def _compact(text):
    """Normalise a name for lookup: drop whitespace and ignore case."""
    return re.sub(r"\s+", "", text).lower()


class NameIndex:
    """Lookup table mapping normalised names to official names."""

    def __init__(self, names):
        self._by_key = {}
        for name in names:
            self._by_key[_compact(name)] = name

    def resolve(self, raw, role):
        """Return the official name for ``raw`` or raise ``InputError``."""
        key = _compact(raw)
        if key in self._by_key:
            return self._by_key[key]
        if key.endswith("站") and key[:-1] in self._by_key:
            return self._by_key[key[:-1]]
        if key + "站" in self._by_key:
            return self._by_key[key + "站"]
        raise InputError(f"{role} '{raw.strip()}' does not exist, please check the station name")


def parse_query(text):
    """Split a 'Start; End' query into two raw station names.

    Raises:
        InputError: If the text does not contain exactly two non-empty parts.
    """
    normalized = text.strip().replace("；", ";")
    parts = normalized.split(";")
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise InputError(FORMAT_ERROR)
    return parts[0].strip(), parts[1].strip()


def resolve_line_preference(raw, line_names):
    """Map a user-supplied line preference string to official line names."""
    if raw is None or not raw.strip():
        return []
    lookup = {_compact(line): line for line in line_names}
    resolved = []
    for part in raw.split(","):
        if not part.strip():
            continue
        key = _compact(part)
        if key not in lookup:
            raise InputError(f"Line preference '{part.strip()}' does not exist, please check the line name")
        if lookup[key] not in resolved:
            resolved.append(lookup[key])
    return resolved


class QuerySession:
    """Holds the network and answers fare/route queries."""

    def __init__(self, data, config):
        self.graph, self.station_to_number = build_network(data)
        self.number_to_name = {number: name for name, number in self.station_to_number.items()}
        self.station_index = NameIndex(self.station_to_number.keys())
        self.config = config

    def run_query(self, text):
        """Process one query and return a ``PathSummary``.

        Raises:
            InputError, PathNotFoundError, FareCalculationError
        """
        start_raw, end_raw = parse_query(text)
        start = self.station_index.resolve(start_raw, "Starting station")
        end = self.station_index.resolve(end_raw, "Ending station")
        if start == end:
            raise InputError("Starting station cannot be the same as the ending station")

        source = self.station_to_number[start]
        target = self.station_to_number[end]
        finder = ShortestPath(self.graph, source, self.config)
        numbers, edges = finder.path_with_edges(target)
        names = [self.number_to_name[number] for number in numbers]
        return build_summary(start, end, names, edges, self.config)


def _build_config(args, line_names):
    preferred = resolve_line_preference(args.line_preference, line_names)
    return PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                             preferred_lines=preferred)


def main(argv=None):
    """Entry point. Returns the process exit code."""
    args = parse_args(argv)

    try:
        data = load_subway_data()
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        issues = DataManager(data).check_integrity()
        if not issues:
            print("Data integrity check passed.")
            return 0
        print(f"Data integrity check found {len(issues)} issue(s):")
        for issue in issues:
            print(f"  - {issue}")
        return 1

    try:
        config = _build_config(args, collect_line_names(data))
        session = QuerySession(data, config)
    except (InputError, ValueError, DataLoadError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    print("Beijing Subway Fare Calculation System")
    print(f"Mode: {config.mode} | Output: {args.output_format}"
          + (f" | File: {args.output_file}" if args.output_file else ""))

    while True:
        try:
            text = input(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not text.strip():
            continue
        if text.strip().lower() in EXIT_COMMANDS:
            break

        try:
            summary = session.run_query(text)
        except (InputError, PathNotFoundError, FareCalculationError) as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # last-resort guard so the session survives
            print(f"Error: unexpected failure while processing query: {exc}")
            continue

        print(render(summary, args.output_format, indent=2))
        if args.output_file:
            try:
                export_report(summary, args.output_file, args.output_format)
            except OSError as exc:
                print(f"Warning: could not write to output file: {exc}")
    return 0
