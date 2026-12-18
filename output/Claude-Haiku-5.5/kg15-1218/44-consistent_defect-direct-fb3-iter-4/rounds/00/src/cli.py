"""Command-line interface for the Beijing Subway fare calculator.

Supports:
- Interactive, continuous queries in the form "Starting Station; Ending Station".
- Command-line options: --output_file, --format, --mode, --max_transfers,
  --line_preference, --check_data.
- Layered error handling for input format, unknown stations, logic errors,
  path calculation and fare calculation.
"""

import argparse
import re
import sys

from data_loader import load_subway_data
from network import SubwayNetwork
from pathfinding import (
    MODE_SHORTEST_DISTANCE,
    VALID_MODES,
    PathfindingConfig,
    ShortestPath,
)
from report import build_path_report, format_json, format_text, write_report_file

INPUT_FORMAT_HINT = "Input format incorrect, please use 'Starting Station; Ending Station' format"
# Accept semicolon (preferred) and comma separators, including full-width forms.
SEPARATOR_PATTERN = re.compile(r"[;,\uff1b\uff0c]")
EXIT_COMMANDS = ("quit", "exit", "q")


def non_negative_int(value):
    """argparse type: a non-negative integer."""
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError(f"invalid integer value: '{value}'")
    if number < 0:
        raise argparse.ArgumentTypeError("value must be a non-negative integer")
    return number


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI).")
    parser.add_argument("--output_file", default=None,
                        help="Export query results to this file.")
    parser.add_argument("--format", dest="output_format", choices=["text", "json"],
                        default="text", help="Output format (default: text).")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_SHORTEST_DISTANCE,
                        help="Path query mode (default: shortest_distance).")
    parser.add_argument("--max_transfers", type=non_negative_int, default=None,
                        help="Maximum number of transfers allowed.")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line(s), e.g. \"Line 1\" (comma separated for several).")
    parser.add_argument("--check_data", action="store_true",
                        help="Run data integrity checks and exit.")
    return parser


def parse_query(text):
    """Split 'Starting Station; Ending Station' input.

    Returns:
        (start, end) tuple of stripped names, or None if the format is wrong.
    """
    parts = [part.strip() for part in SEPARATOR_PATTERN.split(text)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        return None
    return parts[0], parts[1]


def parse_line_preference(value, network):
    """Convert the --line_preference argument into official line names."""
    preferred = []
    if not value:
        return preferred
    for raw in value.split(","):
        raw = raw.strip()
        if not raw:
            continue
        official = network.match_line(raw)
        if official is None:
            print(f"Warning: unknown line '{raw}' ignored for line preference")
        elif official not in preferred:
            preferred.append(official)
    return preferred


class SubwayCLI:
    """Interactive query loop with validation and error handling."""

    def __init__(self, network, config, output_format="text", output_file=None,
                 input_func=input, output_func=print):
        self.network = network
        self.config = config
        self.output_format = output_format
        self.output_file = output_file
        self._input = input_func
        self._output = output_func
        self._reports = []

    def _say(self, message):
        self._output(message)

    def run(self):
        """Run the continuous query loop until the user quits or input ends."""
        self._say("Beijing Subway fare calculator. Enter queries as 'Starting Station; Ending Station'.")
        self._say("Type 'quit' to exit.")
        while True:
            try:
                raw = self._input("\nQuery: ")
            except (EOFError, KeyboardInterrupt):
                self._say("")
                break
            query = raw.strip()
            if not query:
                continue
            if query.lower() in EXIT_COMMANDS:
                break
            try:
                self.process_query(query)
            except Exception as exc:  # last-resort guard keeps the loop alive
                self._say(f"Unexpected error while processing query: {exc}")
        self._say("Goodbye.")
        return 0

    def _resolve(self, raw, label):
        """Resolve a station name, reporting problems. Returns official name or None."""
        result = self.network.resolve_station(raw)
        if result is None:
            self._say(f"{label} station '{raw}' does not exist, please check the station name")
            return None
        name, exact = result
        if not exact:
            self._say(f"{label} station '{raw}' matched to nearest station '{name}'")
        return name

    def process_query(self, raw):
        """Process one query. Returns True if a route was produced and displayed."""
        parsed = parse_query(raw)
        if parsed is None:
            self._say(INPUT_FORMAT_HINT)
            return False

        start_name = self._resolve(parsed[0], "Starting")
        if start_name is None:
            return False
        end_name = self._resolve(parsed[1], "Ending")
        if end_name is None:
            return False

        if start_name == end_name:
            self._say("Starting station cannot be the same as the ending station")
            return False

        try:
            source = self.network.number_of(start_name)
            target = self.network.number_of(end_name)
            search = ShortestPath(self.network.graph, source, self.config)
            if not search.has_path_to(target):
                self._say(f"No route found from '{start_name}' to '{end_name}' with current settings "
                          "(try raising --max_transfers or changing --mode)")
                return False
            vertices, edges = search.path_with_edges(target)
            transfer_count = search.get_transfer_count(target)
        except (KeyError, ValueError, IndexError) as exc:
            self._say(f"Path calculation failed: {exc}")
            return False

        try:
            report = build_path_report(self.network, start_name, end_name, self.config,
                                       vertices, edges, transfer_count)
        except (TypeError, ValueError, ArithmeticError) as exc:
            self._say(f"Fare calculation failed: {exc}")
            return False

        if self.output_format == "json":
            self._say(format_json(report))
        else:
            self._say(format_text(report))

        self._reports.append(report)
        if self.output_file:
            self._export()
        return True

    def _export(self):
        """Write all results of this session to the output file."""
        try:
            write_report_file(self.output_file, self._reports, self.output_format)
        except OSError as exc:
            self._say(f"Could not write output file '{self.output_file}': {exc}")


def main(argv=None):
    """CLI entry point. Returns a process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        data = load_subway_data()
        network = SubwayNetwork(data)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        issues = network.check_integrity()
        if not issues:
            print("Data integrity check passed: no issues found.")
            return 0
        print(f"Data integrity check found {len(issues)} issue(s):")
        for issue in issues:
            print(f" - {issue}")
        return 1

    preferred = parse_line_preference(args.line_preference, network)
    config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                               preferred_lines=preferred)
    cli = SubwayCLI(network, config, output_format=args.output_format,
                    output_file=args.output_file)
    return cli.run()


if __name__ == "__main__":
    sys.exit(main())
