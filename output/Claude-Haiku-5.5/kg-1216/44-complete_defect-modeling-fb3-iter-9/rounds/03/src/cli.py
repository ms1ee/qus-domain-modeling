"""Command-line interface: argument parsing, interactive query loop and error handling."""

import argparse
import sys

from errors import DataError, InvalidQueryError, SubwayError
from query_service import QueryService, parse_station_pair
from models import Query
from pathfinding import VALID_MODES
from reporting import SUPPORTED_FORMATS, ReportGenerator
from subway_network import SubwayNetwork

EXIT_COMMANDS = ("quit", "exit", "q")
PROMPT = "Enter 'Starting Station; Ending Station' (or 'quit' to exit): "


def _non_negative_int(value):
    """argparse type helper accepting non-negative integers."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"'{value}' is not an integer") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value must be non-negative")
    return number


def build_arg_parser():
    """Create the argparse parser for the command-line options."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation system (interactive CLI).",
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="append query results to this file in addition to printing them",
    )
    parser.add_argument(
        "--format",
        choices=SUPPORTED_FORMATS,
        default="text",
        help="output format: text or json (default: text)",
    )
    parser.add_argument(
        "--mode",
        choices=VALID_MODES,
        default="shortest_distance",
        help="path query mode (default: shortest_distance)",
    )
    parser.add_argument(
        "--max_transfers",
        type=_non_negative_int,
        default=None,
        help="maximum number of allowed transfers",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help="preferred subway line, e.g. 'Line 1'",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="run the data integrity check and exit",
    )
    return parser


class SubwayCLI:
    """Interactive session that answers fare queries until the user quits."""

    def __init__(self, args, network, input_func=input, out=print):
        self.args = args
        self.network = network
        self.service = QueryService(network)
        self.generator = ReportGenerator()
        self._input = input_func
        self._out = out

    def run_check_data(self):
        """Run the integrity check, print the result and return an exit code."""
        report = self.network.check_integrity()
        for line in report.render_lines():
            self._out(line)
        return 0 if report.is_ok else 1

    def _write_output_file(self, content):
        """Append rendered content to the configured output file."""
        try:
            with open(self.args.output_file, "a", encoding="utf-8") as handle:
                handle.write(content + "\n\n")
        except OSError as exc:
            self._out(f"Error: cannot write output file '{self.args.output_file}': {exc}")

    def process_query(self, text):
        """Handle one 'Start; End' input line. Returns True on success."""
        try:
            start, end = parse_station_pair(text)
            query = Query(
                start_station=start,
                end_station=end,
                mode=self.args.mode,
                max_transfers=self.args.max_transfers,
                line_preference=self.args.line_preference,
            )
            resolved = self.service.resolve_query(query)
            path = self.service.run_query(resolved)
            report = self.generator.generate(resolved, path, self.args.format)
        except SubwayError as exc:
            self._out(f"Error: {exc}")
            return False
        except Exception as exc:  # defensive: never let a query crash the session
            self._out(f"Error: unexpected failure while processing the query: {exc}")
            return False

        self._out(report.content)
        if self.args.output_file:
            self._write_output_file(report.content)
        return True

    def run(self):
        """Run the continuous query loop. Returns the process exit code."""
        if self.args.check_data:
            return self.run_check_data()

        try:
            self.service.validate_options(
                self.args.mode, self.args.max_transfers, self.args.line_preference
            )
        except InvalidQueryError as exc:
            self._out(f"Error: {exc}")
            return 2

        self._out("Beijing Subway Fare Calculator")
        self._out("Type 'quit' to exit.")
        while True:
            try:
                raw = self._input(PROMPT)
            except (EOFError, KeyboardInterrupt):
                self._out("")
                break
            text = raw.strip()
            if not text:
                continue
            if text.lower() in EXIT_COMMANDS:
                break
            self.process_query(text)
        return 0


def main(argv=None, input_func=input, out=print):
    """Entry point: parse arguments, load data and start the CLI session."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    try:
        network = SubwayNetwork()
    except DataError as exc:
        print(f"Failed to load subway data: {exc}", file=sys.stderr)
        return 1
    cli = SubwayCLI(args, network, input_func=input_func, out=out)
    return cli.run()
