"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import sys
import uuid
from dataclasses import dataclass

from data_checker import DataIntegrityChecker
from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from models import build_graph
from pathfinding import PathNotFoundError, PathfindingConfig, VALID_MODES
from reporter import build_report, write_report
from route_planner import FareCalculationError, StationNotFoundError, plan_route

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
PROMPT = "Enter query as 'Starting Station; Ending Station' (or 'quit' to exit): "
EXIT_WORDS = ("quit", "exit", "q")


class InputFormatError(ValueError):
    """Raised when a query string does not follow the 'Start; End' format."""


@dataclass
class CommandLineOptions:
    """Parsed command-line options.

    Attributes:
        output_file: path to append query results to, or None.
        format: 'text' or 'json'.
        mode: path query mode.
        max_transfers: maximum transfers, or None.
        line_preference: preferred line name, or None.
        check_data: whether to run the data integrity check and exit.
    """

    output_file: object
    format: str
    mode: str
    max_transfers: object
    line_preference: object
    check_data: bool


class Session:
    """A single interactive run of the program."""

    def __init__(self):
        self.session_id = uuid.uuid4().hex
        self.is_active = False
        self.query_count = 0

    def start(self):
        self.is_active = True

    def end(self):
        self.is_active = False


def build_arg_parser():
    """Create the argparse parser for the program."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation system (shortest path and fare query).",
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser


def parse_options(argv=None):
    """Parse command-line arguments into CommandLineOptions."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")
    line_preference = args.line_preference.strip() if args.line_preference else None
    return CommandLineOptions(
        output_file=args.output_file,
        format=args.format,
        mode=args.mode,
        max_transfers=args.max_transfers,
        line_preference=line_preference or None,
        check_data=args.check_data,
    )


def parse_query_text(text):
    """Split 'Starting Station; Ending Station' into two stripped names.

    Raises:
        InputFormatError: if the text does not contain exactly one semicolon
            separating two non-empty names.
    """
    parts = text.split(";")
    if len(parts) != 2:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    return start, end


def run_query(graph, start, end, options):
    """Execute one path and fare query using the given options."""
    preferred = [options.line_preference] if options.line_preference else []
    config = PathfindingConfig(
        mode=options.mode,
        max_transfers=options.max_transfers,
        preferred_lines=preferred,
    )
    return plan_route(graph, start, end, config)


def handle_query(graph, text, options, session):
    """Process one query line. Returns True on success, False on any reported error."""
    try:
        start, end = parse_query_text(text)
    except InputFormatError as exc:
        print(f"Error: {exc}")
        return False

    try:
        route = run_query(graph, start, end, options)
    except StationNotFoundError as exc:
        print(f"Error: {exc}")
        return False
    except ValueError as exc:
        print(f"Logic error: {exc}")
        return False
    except PathNotFoundError as exc:
        print(f"Path calculation error: {exc}")
        return False
    except FareCalculationError as exc:
        print(f"Fare calculation error: {exc}")
        return False
    except Exception as exc:  # defensive catch-all so the session keeps running
        print(f"Unexpected error during path calculation: {exc}")
        return False

    try:
        report = build_report(route, options.format)
    except Exception as exc:
        print(f"Report generation error: {exc}")
        return False

    print(report.content)

    if options.output_file:
        try:
            file_report = build_report(route, options.format, options.output_file)
            write_report(file_report)
            print(f"Result saved to {options.output_file}")
        except OSError as exc:
            print(f"File output error: {exc}")
            return False

    session.query_count += 1
    return True


def run_interactive(graph, options):
    """Run the continuous query loop until the user quits or input ends."""
    session = Session()
    session.start()
    print("Beijing Subway Fare Calculation System")
    print(f"Mode: {options.mode} | Format: {options.format}")
    if options.line_preference and options.line_preference not in graph.lines():
        print(f"Warning: line preference '{options.line_preference}' is not a known line")
    print("")

    while True:
        try:
            raw = input(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print("")
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break
        handle_query(graph, text, options, session)
        print("")

    session.end()
    print(f"Session {session.session_id[:8]} ended after {session.query_count} successful query(ies).")
    return 0


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    options = parse_options(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
        graph = build_graph(data)
    except (DataLoadError, OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if options.check_data:
        checker = DataIntegrityChecker(graph, data)
        passed = checker.run()
        print(checker.summary())
        return 0 if passed else 1

    return run_interactive(graph, options)
