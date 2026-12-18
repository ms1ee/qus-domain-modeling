"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import sys
from datetime import datetime

import report
from data_loader import DataLoadError
from fare_calculator import Sum_money
from models import Query
from pathfinding import MODES, PathfindingConfig, PathNotFoundError, ShortestPath, make_route
from subway_network import SubwayNetwork

INPUT_FORMAT_HINT = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_WORDS = ("exit", "quit", "q")


class QueryError(Exception):
    """Base class for user-facing query errors."""


class InputFormatError(QueryError):
    """The query text does not follow 'Starting Station; Ending Station'."""


class StationNotFoundError(QueryError):
    """A station name does not match any station in the network."""


class LogicValidationError(QueryError):
    """The query is logically invalid (e.g. identical start and end)."""


class FareCalculationError(QueryError):
    """The fare could not be calculated."""


def build_parser():
    """Create the argument parser for the command line."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (Dijkstra-based)."
    )
    parser.add_argument("--output_file", default=None,
                        help="Write each query result to this file.")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="Output format: text or json (default: text).")
    parser.add_argument("--mode", choices=list(MODES), default="shortest_distance",
                        help="Path query mode (default: shortest_distance).")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of allowed transfers.")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line, e.g. 'Line 1'.")
    parser.add_argument("--check_data", action="store_true",
                        help="Run the data integrity check and exit.")
    return parser


def parse_args(argv=None):
    """Parse command-line arguments and validate them."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")
    return args


def parse_query_input(text):
    """Split 'Starting Station; Ending Station' into two raw station names.

    Raises:
        InputFormatError: If the separator is missing or a name is empty.
    """
    if text.count(";") != 1:
        raise InputFormatError(INPUT_FORMAT_HINT)
    start, end = (part.strip() for part in text.split(";"))
    if not start or not end:
        raise InputFormatError(INPUT_FORMAT_HINT)
    return start, end


class CommandLineInterface:
    """Interactive query loop.

    Args:
        network: A ``SubwayNetwork`` instance.
        args: Parsed command-line arguments (``argparse.Namespace``).
        input_func: Function used to read user input (default ``input``).
        output_func: Function used to print output (default ``print``).
    """

    def __init__(self, network, args, input_func=input, output_func=print):
        self.network = network
        self.args = args
        self._input = input_func
        self._output = output_func
        self.is_running = False
        self.preferred_lines = []
        if args.line_preference:
            resolved = network.resolve_line(args.line_preference)
            if resolved is None:
                self._output(
                    f"Warning: line '{args.line_preference}' does not exist; "
                    "line preference ignored."
                )
            else:
                self.preferred_lines = [resolved]

    def build_config(self):
        """Create the PathfindingConfig for the current arguments."""
        return PathfindingConfig(
            mode=self.args.mode,
            max_transfers=self.args.max_transfers,
            preferred_lines=self.preferred_lines,
        )

    def validate_stations(self, raw_start, raw_end):
        """Standardize and validate the two station names.

        Returns:
            tuple: ``(official start name, official end name)``.

        Raises:
            StationNotFoundError: If a station does not exist.
            LogicValidationError: If start and end are the same station.
        """
        start = self.network.resolve_station(raw_start)
        if start is None:
            raise StationNotFoundError(
                f"Starting station '{raw_start}' does not exist, please check the station name"
            )
        end = self.network.resolve_station(raw_end)
        if end is None:
            raise StationNotFoundError(
                f"Ending station '{raw_end}' does not exist, please check the station name"
            )
        if start == end:
            raise LogicValidationError("Starting station cannot be the same as the ending station")
        return start, end

    def compute_route(self, start, end):
        """Run path calculation and build the Route."""
        source = self.network.station_to_number[start]
        target = self.network.station_to_number[end]
        search = ShortestPath(self.network.graph, source, self.build_config())
        return make_route(search, target, self.network.number_to_name)

    def summarize(self, route):
        """Calculate the fare and build the summary."""
        try:
            Sum_money(route.total_distance_meters)
            return report.build_summary(route)
        except (TypeError, ValueError) as exc:
            raise FareCalculationError(f"Fare calculation failed: {exc}") from exc

    def process_query(self, text):
        """Process one 'Start; End' query and print the report.

        Returns:
            str: The rendered report content.
        """
        raw_start, raw_end = parse_query_input(text)
        start, end = self.validate_stations(raw_start, raw_end)
        route = self.compute_route(start, end)
        summary = self.summarize(route)
        query = Query(
            start_station=start,
            end_station=end,
            mode=self.args.mode,
            timestamp=datetime.now(),
        )
        content = report.render(query, route, summary, self.args.format)
        self._output(content)

        if self.args.output_file:
            try:
                report.write_report(content, self.args.output_file)
                self._output(f"Report saved to {self.args.output_file}")
            except OSError as exc:
                self._output(f"Error: could not write output file ({exc})")
        return content

    def check_data(self):
        """Run the data integrity check and print the result.

        Returns:
            int: 0 if the check passed, 1 otherwise.
        """
        issues = self.network.check_integrity()
        if not issues:
            self._output("Data integrity check passed.")
            return 0
        self._output(f"Data integrity check found {len(issues)} issue(s):")
        for issue in issues:
            self._output(f"  - {issue}")
        return 1

    def run(self):
        """Run the continuous query loop until the user exits.

        Returns:
            int: Process exit code.
        """
        if self.args.check_data:
            return self.check_data()

        self.is_running = True
        self._output("Beijing Subway fare calculation system")
        self._output("Enter 'Starting Station; Ending Station' (or 'exit' to quit).")
        while self.is_running:
            try:
                raw = self._input("> ")
            except (EOFError, KeyboardInterrupt):
                self._output("")
                break
            text = raw.strip()
            if not text:
                continue
            if text.lower() in EXIT_WORDS:
                break
            try:
                self.process_query(text)
            except QueryError as exc:
                self._output(f"Error: {exc}")
            except PathNotFoundError as exc:
                self._output(f"Error: no route found ({exc})")
            except Exception as exc:  # keep the session alive on unexpected failures
                self._output(f"Error: unexpected failure while processing query ({exc})")
        self.is_running = False
        return 0


def main(argv=None, input_func=input, output_func=print):
    """Program entry point.

    Returns:
        int: Process exit code.
    """
    args = parse_args(argv)
    try:
        network = SubwayNetwork()
    except DataLoadError as exc:
        output_func(f"Error: {exc}")
        return 1
    cli = CommandLineInterface(network, args, input_func, output_func)
    return cli.run()


if __name__ == "__main__":
    sys.exit(main())
