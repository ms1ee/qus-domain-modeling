"""Command-line interface: argument parsing, input validation, query loop and error handling."""

import argparse
import re
import sys
from datetime import datetime

from data_checker import DataIntegrityChecker
from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from models import DataFormatError, SubwayNetwork
from pathfinding import DEFAULT_MAX_TRANSFERS, VALID_MODES, PathfindingConfig, ShortestPath
from reporting import Query, build_route, generate_report, summarize, write_report

FORMAT_CHOICES = ("text", "json")
EXIT_COMMANDS = ("quit", "exit", "q")
SEPARATOR_PATTERN = re.compile(r"[;；,，]")
FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class QueryError(Exception):
    """Base class for user-facing errors of a query."""


class QueryFormatError(QueryError):
    """The input does not follow the 'Starting Station; Ending Station' format."""


class StationNotFoundError(QueryError):
    """A station given by the user does not exist."""


class LogicalQueryError(QueryError):
    """The query is logically invalid (e.g. same start and end station)."""


class PathCalculationError(QueryError):
    """The path could not be computed."""


class FareCalculationError(QueryError):
    """The fare or summary could not be computed."""


def parse_query(text):
    """Split a 'Starting Station; Ending Station' input into two non-empty names."""
    if text is None or not text.strip():
        raise QueryFormatError(FORMAT_MESSAGE)
    parts = SEPARATOR_PATTERN.split(text)
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise QueryFormatError(FORMAT_MESSAGE)
    return parts[0].strip(), parts[1].strip()


def validate_query(network, start_text, end_text):
    """Standardise and verify both station names and the logic of the query.

    Returns:
        tuple: (official start station name, official end station name).
    """
    start = network.standardize_station_name(start_text)
    if start is None:
        raise StationNotFoundError(
            f"Starting station '{start_text}' does not exist, please check the station name"
        )
    end = network.standardize_station_name(end_text)
    if end is None:
        raise StationNotFoundError(
            f"Ending station '{end_text}' does not exist, please check the station name"
        )
    if start == end:
        raise LogicalQueryError("Starting station cannot be the same as the ending station")
    return start, end


def resolve_preferred_lines(network, spec):
    """Parse a comma-separated --line_preference value into official line names.

    Raises:
        ValueError: If a line name is unknown.
    """
    if not spec:
        return []
    resolved = []
    unknown = []
    for item in spec.split(","):
        item = item.strip()
        if not item:
            continue
        official = network.standardize_line_name(item)
        if official is None:
            unknown.append(item)
        elif official not in resolved:
            resolved.append(official)
    if unknown:
        raise ValueError(f"unknown line(s) in --line_preference: {', '.join(unknown)}")
    return resolved


def compute_route(network, start, end, config):
    """Compute the best route between two official station names.

    Returns:
        Route: the computed route.

    Raises:
        PathCalculationError: If no route exists or the computation fails.
    """
    try:
        source = network.number_of(start)
        target = network.number_of(end)
        finder = ShortestPath(network.graph, source, config)
        nodes, edges = finder.path_with_edges(target)
        if not nodes:
            raise PathCalculationError(
                f"No route found from '{start}' to '{end}' "
                f"within the transfer limit of {config.max_transfers}"
            )
        return build_route(network, nodes, edges)
    except PathCalculationError:
        raise
    except (KeyError, ValueError, IndexError) as exc:
        raise PathCalculationError(f"Path calculation failed: {exc}") from exc


class SubwayCLI:
    """Interactive / single-shot query processor.

    Args:
        network: The loaded ``SubwayNetwork``.
        options: Parsed argparse namespace.
        preferred_lines: Resolved list of preferred line names.
        output_stream: Stream for normal output (defaults to ``sys.stdout``).
    """

    def __init__(self, network, options, preferred_lines, output_stream=None):
        self.network = network
        self.output_file = options.output_file
        self.output_format = options.format
        self.mode = options.mode
        self.max_transfers = options.max_transfers
        self.preferred_lines = list(preferred_lines)
        self.out = output_stream or sys.stdout

    def _config(self):
        return PathfindingConfig(
            mode=self.mode,
            max_transfers=self.max_transfers,
            preferred_lines=self.preferred_lines,
        )

    def process_query(self, text):
        """Process one query text and return the generated report content.

        Raises:
            QueryError: For any user-facing problem with the query.
        """
        start_text, end_text = parse_query(text)
        start, end = validate_query(self.network, start_text, end_text)
        config = self._config()
        route = compute_route(self.network, start, end, config)
        try:
            summary = summarize(route)
        except (TypeError, ValueError) as exc:
            raise FareCalculationError(f"Fare calculation failed: {exc}") from exc
        query = Query(start, end, config.mode, datetime.now())
        report = generate_report(query, route, summary, self.output_format)
        if self.output_file:
            write_report(report, self.output_file)
        return report.content

    def handle_query(self, text):
        """Run a query, print the result or the error. Returns True on success."""
        try:
            content = self.process_query(text)
        except QueryError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return False
        except OSError as exc:
            print(f"Error: cannot write output file: {exc}", file=sys.stderr)
            return False
        except Exception as exc:  # last-resort guard so the session keeps running
            print(f"Error: unexpected failure while processing the query: {exc}", file=sys.stderr)
            return False
        print(content, file=self.out)
        if self.output_file:
            print(f"Result exported to {self.output_file}", file=self.out)
        return True

    def run_interactive(self, input_func=input):
        """Continuously read queries until the user quits or input ends."""
        print("Beijing Subway fare calculator", file=self.out)
        print("Enter 'Starting Station; Ending Station' (or 'quit' to exit).", file=self.out)
        while True:
            try:
                line = input_func("Query> ")
            except (EOFError, KeyboardInterrupt):
                print(file=self.out)
                break
            if not line.strip():
                continue
            if line.strip().lower() in EXIT_COMMANDS:
                break
            self.handle_query(line)


def build_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (shortest path and fare)."
    )
    parser.add_argument("--output_file", default=None,
                        help="export query results to this file")
    parser.add_argument("--format", choices=FORMAT_CHOICES, default="text",
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default="comprehensive",
                        help="path query mode (default: comprehensive)")
    parser.add_argument("--max_transfers", type=int, default=DEFAULT_MAX_TRANSFERS,
                        help=f"maximum number of transfers (default: {DEFAULT_MAX_TRANSFERS})")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), e.g. 'Line 1' or 'Line 1,Line 2'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    parser.add_argument("--query", default=None,
                        help="run one query 'Starting Station; Ending Station' and exit")
    return parser


def main(argv=None):
    """Entry point of the CLI. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        data = load_subway_data(DATA_FILE_PATH)
        network = SubwayNetwork.from_data(data, DATA_FILE_PATH)
    except (DataLoadError, DataFormatError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        checker = DataIntegrityChecker()
        checker.run(network)
        print(checker.format_report())
        return 0 if checker.all_ok else 1

    try:
        preferred = resolve_preferred_lines(network, args.line_preference)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    cli = SubwayCLI(network, args, preferred)
    if args.query is not None:
        return 0 if cli.handle_query(args.query) else 1
    cli.run_interactive()
    return 0
