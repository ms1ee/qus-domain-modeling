"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import sys

from data_loader import DataLoadError, load_subway_data
from integrity import DataIntegrityChecker
from network import build_network
from pathfinding import (
    MODE_SHORTEST_DISTANCE,
    VALID_MODES,
    PathfindingConfig,
    PathNotFoundError,
    ShortestPath,
)
from report import FORMAT_TEXT, VALID_FORMATS, build_summary, render_report

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_WORDS = ("quit", "exit", "q")
WELCOME_MESSAGE = (
    "Beijing Subway Fare Calculation System\n"
    "Enter a query as 'Starting Station; Ending Station' (or 'quit' to exit)."
)


class CLIError(Exception):
    """A user-facing error that is printed without a stack trace."""


def parse_arguments(argv=None):
    """Parse command-line arguments.

    Returns:
        argparse.Namespace with output_file, format, mode, max_transfers,
        line_preference and check_data attributes.
    """
    parser = argparse.ArgumentParser(description="Beijing Subway fare calculation system")
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", dest="format", choices=VALID_FORMATS, default=FORMAT_TEXT,
                        help="output format: text or json")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    args = parser.parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")
    return args


def parse_query_input(text):
    """Split 'Starting Station; Ending Station' into two stripped names.

    Raises:
        CLIError: If the input does not contain exactly one semicolon or a name is empty.
    """
    parts = text.split(";")
    if len(parts) != 2:
        raise CLIError(INPUT_FORMAT_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise CLIError(INPUT_FORMAT_MESSAGE)
    return start, end


def _normalize_name(name):
    """Normalize a name for lenient matching (ignores whitespace and case)."""
    return "".join(name.split()).lower()


def resolve_station(raw, network, role):
    """Map user input to an official station name.

    Args:
        raw: The user-provided station name.
        network: SubwayNetwork.
        role: "Starting" or "Ending", used in error messages.

    Raises:
        CLIError: If no unique official station matches.
    """
    if network.has_station(raw):
        return raw
    key = _normalize_name(raw)
    matches = [name for name in network.station_names() if _normalize_name(name) == key]
    if len(matches) == 1:
        return matches[0]
    raise CLIError(f"{role} station '{raw}' does not exist, please check the station name")


def resolve_line(raw, network):
    """Return the official line name matching ``raw``, or None if unknown."""
    key = _normalize_name(raw)
    for line in network.lines():
        if _normalize_name(line) == key:
            return line
    return None


class SubwayCLI:
    """Interactive query loop with validation, reporting and optional file export."""

    def __init__(self, network, args, preferred_lines=None, input_func=input):
        """Create the CLI.

        Args:
            network: SubwayNetwork to query.
            args: Parsed command-line arguments.
            preferred_lines: List of preferred line names (already validated).
            input_func: Function used to read user input (injectable for testing).
        """
        self._network = network
        self._args = args
        self._preferred = list(preferred_lines or [])
        self._input = input_func

    def process_query(self, text):
        """Validate a query string, compute the route and return the rendered report.

        Raises:
            CLIError: For any user-facing validation or calculation failure.
        """
        start_raw, end_raw = parse_query_input(text)
        start = resolve_station(start_raw, self._network, "Starting")
        end = resolve_station(end_raw, self._network, "Ending")
        if start == end:
            raise CLIError("Starting station cannot be the same as the ending station")

        config = PathfindingConfig(
            mode=self._args.mode,
            max_transfers=self._args.max_transfers,
            preferred_lines=self._preferred,
        )
        try:
            path = ShortestPath(self._network.graph, self._network.number_of(start), config)
            nodes, edges = path.path_with_edges(self._network.number_of(end))
        except PathNotFoundError:
            raise CLIError(f"No route found from '{start}' to '{end}' under the current constraints")
        except (ValueError, KeyError, IndexError) as exc:
            raise CLIError(f"Path calculation failed: {exc}")

        station_names = [self._network.name_of(node) for node in nodes]
        try:
            summary = build_summary(start, end, config.mode, station_names, edges)
            return render_report(summary, self._args.format)
        except (ValueError, TypeError, ArithmeticError) as exc:
            raise CLIError(f"Fare calculation failed: {exc}")

    def _write_output(self, report):
        """Append a rendered report to the output file if one was requested."""
        path = self._args.output_file
        if not path:
            return
        try:
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(report + "\n\n")
        except OSError as exc:
            raise CLIError(f"Cannot write output file '{path}': {exc}")

    def run(self):
        """Run the continuous query loop until the user quits. Returns the exit code."""
        print(WELCOME_MESSAGE)
        while True:
            try:
                line = self._input("Query> ")
            except (EOFError, KeyboardInterrupt):
                print("\nGoodbye.")
                break
            text = line.strip()
            if not text:
                continue
            if text.lower() in EXIT_WORDS:
                print("Goodbye.")
                break
            try:
                report = self.process_query(text)
                print(report)
                self._write_output(report)
            except CLIError as exc:
                print(f"Error: {exc}")
            except Exception as exc:  # last-resort guard to keep the session alive
                print(f"Unexpected error: {exc}")
        return 0


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    args = parse_arguments(argv)
    try:
        data = load_subway_data()
        network = build_network(data)
    except (DataLoadError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        checker = DataIntegrityChecker(data, network)
        checker.check()
        for line in checker.report_lines():
            print(line)
        return 0 if checker.last_check_passed else 1

    preferred = []
    if args.line_preference:
        line = resolve_line(args.line_preference, network)
        if line is None:
            print(f"Warning: line preference '{args.line_preference}' is not in the dataset; ignored",
                  file=sys.stderr)
        else:
            preferred = [line]

    cli = SubwayCLI(network, args, preferred_lines=preferred)
    return cli.run()
