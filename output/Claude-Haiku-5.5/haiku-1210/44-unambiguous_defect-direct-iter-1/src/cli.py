"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import re
import sys

from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from network import StationNotFoundError, SubwayNetwork
from pathfinding import VALID_MODES, PathfindingConfig
from report import export_to_file, format_text, render_results, to_json_string
from route_service import RouteError, RouteResult, query_route

SEPARATOR_PATTERN = re.compile(r"\s*[;；,，]\s*")
QUIT_COMMANDS = {"quit", "exit", "q"}
HELP_COMMANDS = {"help", "h", "?"}

HELP_TEXT = """Enter a query in the form:  Starting Station; Ending Station
Accepted separators: ';' (or '；', ',', '，')
Commands: help - show this message, quit - leave the program"""


class InputFormatError(ValueError):
    """Raised when a query line does not follow the 'Start; End' format."""


def parse_line_preference(text):
    """Split a comma-separated line preference string into a list of line names."""
    if not text:
        return []
    return [part.strip() for part in text.split(",") if part.strip()]


def parse_query(text):
    """Split an input line into ``(starting station, ending station)``."""
    parts = SEPARATOR_PATTERN.split(text.strip())
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise InputFormatError("Input format incorrect, please use 'Starting Station; Ending Station' format")
    return parts[0].strip(), parts[1].strip()


def build_parser():
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation and route planning system.")
    parser.add_argument("--output_file", default=None,
                        help="Export query results to this file (rewritten after each query)")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="Output format: text or json (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default="shortest_distance",
                        help="Path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line(s), e.g. \"Line 1\" or comma-separated list")
    parser.add_argument("--check_data", action="store_true",
                        help="Run data integrity checks and exit")
    return parser


class QuerySession:
    """Interactive query loop supporting multiple sequential queries."""

    def __init__(self, network, config, output_format="text", output_file=None):
        self.network = network
        self.config = config
        self.output_format = output_format
        self.output_file = output_file
        self.results = []

    def print_welcome(self):
        print("Beijing Subway Fare Calculator")
        print(f"Mode: {self.config.mode}"
              + (f", max transfers: {self.config.max_transfers}" if self.config.max_transfers is not None else "")
              + (f", preferred lines: {', '.join(self.config.preferred_lines)}" if self.config.preferred_lines else ""))
        print(HELP_TEXT)

    def resolve(self, raw, label):
        """Standardise a station name, raising a user-friendly error if it does not exist."""
        name = self.network.standardize_station_name(raw)
        if name is None:
            raise StationNotFoundError(f"{label} station '{raw}' does not exist, please check the station name")
        return name

    def process_query(self, text):
        """Parse, validate and answer a single query line."""
        start_raw, end_raw = parse_query(text)
        start = self.resolve(start_raw, "Starting")
        end = self.resolve(end_raw, "Ending")
        if start == end:
            raise RouteError("Starting station cannot be the same as the ending station")
        return query_route(self.network, start, end, self.config)

    def _emit(self, result):
        self.results.append(result)
        if self.output_format == "json":
            print(to_json_string(result))
        else:
            print(format_text(result))
        if self.output_file:
            self._write_output_file()

    def _write_output_file(self):
        try:
            path = export_to_file(render_results(self.results, self.output_format), self.output_file)
            print(f"Results exported to {path}")
        except OSError as exc:
            print(f"Error: cannot write output file '{self.output_file}': {exc}", file=sys.stderr)

    def handle_input(self, text):
        """Handle one line of user input. Returns False when the session should end."""
        command = text.strip().lower()
        if command in QUIT_COMMANDS:
            return False
        if command in HELP_COMMANDS:
            print(HELP_TEXT)
            return True
        try:
            result = self.process_query(text)
        except InputFormatError as exc:
            print(f"Error: {exc}", file=sys.stderr)
        except StationNotFoundError as exc:
            print(f"Error: {exc}", file=sys.stderr)
        except RouteError as exc:
            print(f"Error: {exc}", file=sys.stderr)
        except Exception as exc:  # last-resort guard so the session survives unexpected failures
            print(f"Error: unexpected failure while processing query: {exc}", file=sys.stderr)
        else:
            self._emit(result)
        return True

    def run(self):
        """Run the interactive loop until quit, EOF or interrupt."""
        self.print_welcome()
        while True:
            try:
                text = input("Query> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not text.strip():
                continue
            if not self.handle_input(text):
                break
        print("Goodbye.")
        return 0


def run_check_data(network):
    """Print the data integrity report. Returns 1 if any ERROR was found, else 0."""
    print(f"Network: {len(network.station_names())} stations, "
          f"{len(network.line_names())} lines, {network.graph.num_edges} connections")
    issues = network.check_integrity()
    if not issues:
        print("Data integrity check passed: no issues found.")
        return 0
    for severity, message in issues:
        print(f"[{severity}] {message}")
    errors = [item for item in issues if item[0] == "ERROR"]
    warnings = len(issues) - len(errors)
    print(f"Check finished: {len(errors)} error(s), {warnings} warning(s).")
    return 1 if errors else 0


def main(argv=None):
    """CLI entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    try:
        network = SubwayNetwork(data)
    except ValueError as exc:
        print(f"Error: cannot build subway network: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_check_data(network)

    try:
        preferred = parse_line_preference(args.line_preference)
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                                   preferred_lines=preferred)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    known_lines = set(network.line_names())
    for line in config.preferred_lines:
        if line not in known_lines:
            print(f"Warning: preferred line '{line}' is not a known line", file=sys.stderr)

    session = QuerySession(network, config, args.format, args.output_file)
    return session.run()


if __name__ == "__main__":
    sys.exit(main())
