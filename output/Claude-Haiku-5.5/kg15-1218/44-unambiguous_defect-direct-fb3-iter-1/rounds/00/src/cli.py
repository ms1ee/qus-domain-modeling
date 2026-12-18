"""Command-line interface for the Beijing Subway fare calculation system.

Usage examples:

    python src/main.py
    python src/main.py --mode least_transfer --max_transfers 1
    python src/main.py --format json --output_file out/result.json
    python src/main.py --check_data
"""

import argparse
import re
import sys

from data_loader import DataError
from data_manager import DataIntegrityChecker
from path_report import format_batch, export_report, format_report
from pathfinding import PathfindingConfig
from route_service import RouteError, plan_route, resolve_station_name
from subway_network import SubwayNetwork


_FIELD_SEPARATOR = re.compile(r"[;；,，]")

HELP_TEXT = """Commands:
  <Starting Station>; <Ending Station>   Query the route and fare
  :mode <name>             shortest_distance | least_transfer | comprehensive
  :transfers <n|none>      Set the maximum number of transfers
  :preference <line|none>  Set the preferred line (e.g. "Line 1")
  :lines                   List all subway lines
  :check                   Run the data integrity check
  :set_distance A; B; m    Update the distance between two connected stations
  :add_connection A; B; m; line
                           Add a direct connection between two stations
  :rename_station old; new Rename a station
  :help                    Show this help
  quit                     Exit the program"""


class InputFormatError(ValueError):
    """Raised when a query does not follow the 'Start; End' format."""


def split_fields(text):
    """Split user input on ';' (or ',' / full-width variants) and strip fields."""
    return [part.strip() for part in _FIELD_SEPARATOR.split(text)]


def parse_query(text):
    """Parse 'Starting Station; Ending Station' into two station names."""
    fields = split_fields(text)
    if len(fields) != 2 or not all(fields):
        raise InputFormatError(
            "Input format incorrect, please use 'Starting Station; Ending Station' format"
        )
    return fields[0], fields[1]


def build_parser():
    """Create the argument parser for the command-line options."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway route and fare calculator.",
    )
    parser.add_argument(
        "--output_file", default=None,
        help="export query results to this file (overwritten with all results so far)",
    )
    parser.add_argument(
        "--format", dest="output_format", choices=("text", "json"), default="text",
        help="output format (default: text)",
    )
    parser.add_argument(
        "--mode", choices=PathfindingConfig.VALID_MODES, default="shortest_distance",
        help="path query mode (default: shortest_distance)",
    )
    parser.add_argument(
        "--max_transfers", type=int, default=None,
        help="maximum number of transfers allowed",
    )
    parser.add_argument(
        "--line_preference", default=None,
        help='preferred line, e.g. "Line 1"',
    )
    parser.add_argument(
        "--check_data", action="store_true",
        help="run the data integrity check and exit",
    )
    return parser


def build_config(args, network):
    """Create a ``PathfindingConfig`` from parsed command-line arguments.

    Raises:
        ValueError: for invalid option values.
    """
    if args.max_transfers is not None and args.max_transfers < 0:
        raise ValueError("--max_transfers must be a non-negative integer")
    preferred = []
    if args.line_preference:
        canonical = network.resolve_line(args.line_preference)
        if canonical is None:
            raise ValueError(
                f"line preference '{args.line_preference}' does not match any line in the network"
            )
        preferred = [canonical]
    return PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
    )


class QuerySession:
    """Holds the network, the query configuration and the results so far."""

    def __init__(self, network, config, output_format="text", output_file=None):
        self.network = network
        self.config = config
        self.output_format = output_format
        self.output_file = output_file
        self.results = []

    def execute(self, text):
        """Run a query or a command and return the text to display."""
        if text.startswith(":"):
            return self._run_command(text[1:])
        return self._run_query(text)

    def _run_query(self, text):
        start, end = parse_query(text)
        result = plan_route(self.network, start, end, self.config)
        self.results.append(result)
        output = format_report(result, self.output_format)
        if self.output_file:
            self._export()
            output += f"\n(results exported to {self.output_file})"
        return output

    def _export(self):
        content = format_batch(self.results, self.output_format)
        export_report(content, self.output_file)

    def _run_command(self, body):
        parts = body.strip().split(None, 1)
        if not parts:
            return HELP_TEXT
        command = parts[0].lower()
        argument = parts[1] if len(parts) > 1 else ""

        if command in ("help", "h"):
            return HELP_TEXT
        if command == "check":
            return DataIntegrityChecker(self.network).run().format()
        if command == "lines":
            return ", ".join(self.network.lines())
        if command == "mode":
            mode = argument.strip()
            previous = self.config.mode
            self.config.mode = mode
            try:
                self.config.validate()
            except ValueError:
                self.config.mode = previous
                raise
            return f"Query mode set to {mode}"
        if command == "transfers":
            value = argument.strip().lower()
            previous = self.config.max_transfers
            if value in ("", "none", "off"):
                self.config.max_transfers = None
            else:
                try:
                    self.config.max_transfers = int(value)
                except ValueError as exc:
                    raise ValueError("maximum transfers must be an integer or 'none'") from exc
            try:
                self.config.validate()
            except ValueError:
                self.config.max_transfers = previous
                raise
            limit = "no limit" if self.config.max_transfers is None else self.config.max_transfers
            return f"Maximum transfers set to {limit}"
        if command == "preference":
            value = argument.strip()
            if value.lower() in ("", "none", "off"):
                self.config.preferred_lines = []
                return "Line preference cleared"
            canonical = self.network.resolve_line(value)
            if canonical is None:
                raise ValueError(f"line '{value}' does not exist")
            self.config.preferred_lines = [canonical]
            return f"Preferred line set to {canonical}"
        if command == "set_distance":
            fields = split_fields(argument)
            if len(fields) != 3:
                raise ValueError("usage: :set_distance <Station A>; <Station B>; <meters>")
            station_a = resolve_station_name(self.network, fields[0], "First")
            station_b = resolve_station_name(self.network, fields[1], "Second")
            count = self.network.update_distance(station_a, station_b, fields[2])
            return f"Distance between {station_a} and {station_b} updated ({count} connection(s))"
        if command == "add_connection":
            fields = split_fields(argument)
            if len(fields) != 4:
                raise ValueError("usage: :add_connection <Station A>; <Station B>; <meters>; <line>")
            station_a = resolve_station_name(self.network, fields[0], "First")
            station_b = resolve_station_name(self.network, fields[1], "Second")
            self.network.add_connection(station_a, station_b, fields[2], fields[3])
            return f"Connection added: {station_a} - {station_b} on {fields[3]}"
        if command == "rename_station":
            fields = split_fields(argument)
            if len(fields) != 2:
                raise ValueError("usage: :rename_station <old name>; <new name>")
            old = resolve_station_name(self.network, fields[0], "Station")
            new = self.network.rename_station(old, fields[1])
            return f"Station '{old}' renamed to '{new}'"
        raise ValueError(f"unknown command ':{command}', type :help for available commands")


def run_interactive(session, input_func=input, output=print):
    """Read queries from standard input until the user quits or input ends.

    Returns:
        Process exit code (0 on normal exit).
    """
    output("Enter 'Starting Station; Ending Station' to query a route "
           "(:help for commands, 'quit' to exit).")
    while True:
        try:
            line = input_func("> ")
        except (EOFError, KeyboardInterrupt):
            output("")
            break
        text = line.strip()
        if not text:
            continue
        if text.lower() in ("quit", "exit", "q"):
            break
        try:
            output(session.execute(text))
        except InputFormatError as exc:
            output(f"Error: {exc}")
        except RouteError as exc:
            output(f"Error: {exc}")
        except OSError as exc:
            output(f"Error: could not write output file: {exc}")
        except ValueError as exc:
            output(f"Error: {exc}")
        except Exception as exc:  # keep the session alive on unexpected failures
            output(f"Unexpected error: {exc}")
    return 0


def main(argv=None):
    """Program main function. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        network = SubwayNetwork()
    except (DataError, OSError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = DataIntegrityChecker(network).run()
        print(report.format())
        return 0 if report.ok else 1

    try:
        config = build_config(args, network)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    session = QuerySession(
        network, config, output_format=args.output_format, output_file=args.output_file
    )
    print("Beijing Subway fare calculation system")
    return run_interactive(session)
