"""Command-line interface of the Beijing Subway fare calculation system."""

import argparse
import re
import sys

from data_loader import DATA_FILE_PATH, load_subway_data
from data_manager import DataManager
from network import SubwayNetwork
from pathfinding import MODE_COMPREHENSIVE, MODES, PathfindingConfig
from route_planner import RouteError, plan_route
from visualization import format_route_json, format_route_text, write_output

SEPARATOR_PATTERN = re.compile(r"[;；,，]")
QUIT_WORDS = {"q", "quit", "exit"}


class QueryFormatError(ValueError):
    """Raised when a query string does not follow 'Start; End'."""


class StationNotFoundError(ValueError):
    """Raised when a station name is not in the network."""


def build_arg_parser():
    """Create the argparse parser for the program."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculator (shortest path + fare).")
    parser.add_argument("--output_file", default=None,
                        help="write query results to this file")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(MODES), default=MODE_COMPREHENSIVE,
                        help="path query mode (default: comprehensive)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line, e.g. 'Line 1' (comma-separated for several)")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    parser.add_argument("--query", default=None,
                        help="run a single query 'Starting Station; Ending Station' and exit")
    return parser


def parse_query(text):
    """Split a 'Starting Station; Ending Station' string into two raw names."""
    parts = [p.strip() for p in SEPARATOR_PATTERN.split(text)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise QueryFormatError(
            "Input format incorrect, please use 'Starting Station; Ending Station' format")
    return parts[0], parts[1]


def resolve_station(network, raw_name, role):
    """Return the official station name for ``raw_name`` or raise StationNotFoundError."""
    official = network.standardize_station(raw_name)
    if official is None:
        raise StationNotFoundError(
            f"{role} station '{raw_name}' does not exist, please check the station name")
    return official


def execute_query(network, text, config, fmt):
    """Parse, validate, plan and render one query. Returns the rendered output."""
    start_raw, end_raw = parse_query(text)
    start = resolve_station(network, start_raw, "Starting")
    end = resolve_station(network, end_raw, "Ending")
    route = plan_route(network, start, end, config)
    if fmt == "json":
        return format_route_json(route)
    return format_route_text(route)


class QuerySession:
    """Runs one or more queries and handles output and error reporting."""

    def __init__(self, network, config, fmt, output_file=None):
        self.network = network
        self.config = config
        self.fmt = fmt
        self.output_file = output_file
        self._written = False

    def handle(self, text):
        """Process one query string. Returns True on success."""
        try:
            output = execute_query(self.network, text, self.config, self.fmt)
        except (QueryFormatError, StationNotFoundError, RouteError) as exc:
            print(f"Error: {exc}")
            return False
        except Exception as exc:  # defensive: never crash the interactive session
            print(f"Error: unexpected failure while calculating the route: {exc}")
            return False

        print(output)
        if self.output_file:
            try:
                write_output(output, self.output_file, append=self._written)
            except OSError as exc:
                print(f"Error: could not write output file: {exc}")
                return False
            self._written = True
            print(f"Result saved to {self.output_file}")
        return True

    def run_once(self, text):
        """Run a single query and return a process exit code."""
        return 0 if self.handle(text) else 1

    def run_interactive(self):
        """Run the continuous query loop until the user quits."""
        print("Beijing Subway fare calculator.")
        print("Enter 'Starting Station; Ending Station' to query, or 'quit' to exit.")
        while True:
            try:
                text = input("> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                return 0
            if not text:
                continue
            if text.lower() in QUIT_WORDS:
                return 0
            self.handle(text)


def main(argv=None):
    """Program entry. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except (OSError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = DataManager(data).check_integrity()
        print(report.format())
        return 0 if report.ok else 1

    try:
        network = SubwayNetwork(data)
    except (KeyError, TypeError, ValueError) as exc:
        print(f"Error: failed to build subway network: {exc}", file=sys.stderr)
        return 1

    preferred = []
    if args.line_preference:
        for raw in args.line_preference.split(","):
            if not raw.strip():
                continue
            official = network.standardize_line(raw)
            if official is None:
                print(f"Error: line '{raw.strip()}' does not exist. "
                      f"Available lines: {', '.join(network.all_lines())}", file=sys.stderr)
                return 2
            preferred.append(official)

    try:
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                                   preferred_lines=preferred)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    session = QuerySession(network, config, args.format, args.output_file)
    if args.query is not None:
        return session.run_once(args.query)
    return session.run_interactive()
