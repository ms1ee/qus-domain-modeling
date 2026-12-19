"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import sys

from data_loader import DataLoadError
from data_manager import check_integrity
from network import SubwayNetwork
from pathfinding import PathfindingConfig
from route_report import RouteError, export_report, find_route, format_json, format_text

SEPARATORS = (";", "；", ",", "，")
QUIT_COMMANDS = ("q", "quit", "exit")
HELP_LIST = ("help", "h", "?")
FORMAT_ERROR = "Input format incorrect, please use 'Starting Station; Ending Station' format"

WELCOME_TEXT = """Beijing Subway Fare Calculator
Enter a query as 'Starting Station; Ending Station'.
Type 'help' for more information, or 'q' to quit."""

HELP_TEXT = """Usage:
  Enter 'Starting Station; Ending Station' (separators ';', ',' also accepted)
  Examples: 西直门; 国贸
  Commands: help, q (quit)"""


class InputFormatError(ValueError):
    """Raised when a query line does not follow the expected format."""


def _non_negative_int(text):
    try:
        value = int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"expected an integer, got '{text}'") from exc
    if value < 0:
        raise argparse.ArgumentTypeError("must be a non-negative integer")
    return value


def build_parser():
    """Create the argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway route and fare calculator.")
    parser.add_argument("--output_file", default=None,
                        help="export the latest query result to this file")
    parser.add_argument("--format", dest="output_format", choices=("text", "json"), default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=PathfindingConfig.MODES, default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help='preferred line(s), e.g. "Line 1" (comma separated for several)')
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser


def parse_args(argv=None):
    """Parse command-line arguments."""
    return build_parser().parse_args(argv)


def parse_query(text):
    """Split a query line into (starting station, ending station).

    Raises:
        InputFormatError: if the separator is missing or a part is empty.
    """
    found = [(text.index(sep), sep) for sep in SEPARATORS if sep in text]
    if not found:
        raise InputFormatError(FORMAT_ERROR)
    _, separator = min(found)
    left, _, right = text.partition(separator)
    left = left.strip()
    right = right.strip()
    if not left or not right or any(sep in right for sep in SEPARATORS):
        raise InputFormatError(FORMAT_ERROR)
    return left, right


def parse_preferences(text):
    """Split a comma-separated line preference string into a list."""
    if not text:
        return []
    return [part.strip() for part in text.split(",") if part.strip()]


def run_query(network, config, text, output_format="text", output_file=None):
    """Execute one query line, print the result and optionally export it.

    Returns:
        bool: True on success, False if an error was reported.
    """
    try:
        start, end = parse_query(text)
    except InputFormatError as exc:
        print(f"Error: {exc}")
        return False

    try:
        result = find_route(network, start, end, config)
    except RouteError as exc:
        print(f"Error: {exc}")
        return False
    except Exception as exc:  # path calculation safety net
        print(f"Error: unexpected failure while calculating the route: {exc}")
        return False

    try:
        content = format_json(result) if output_format == "json" else format_text(result)
    except Exception as exc:  # report/fare generation safety net
        print(f"Error: failed to generate the report: {exc}")
        return False

    print(content)

    if output_file:
        try:
            export_report(content, output_file)
            print(f"Result exported to {output_file}")
        except OSError as exc:
            print(f"Error: could not write output file '{output_file}': {exc}")
            return False
    return True


def interactive_loop(network, config, output_format="text", output_file=None, reader=input):
    """Read queries until the user quits or input ends."""
    print(WELCOME_TEXT)
    while True:
        try:
            raw = reader("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        lowered = text.lower()
        if lowered in QUIT_COMMANDS:
            break
        if lowered in HELP_LIST:
            print(HELP_TEXT)
            continue
        run_query(network, config, text, output_format, output_file)
    return 0


def _configure_stdio():
    """Use UTF-8 for console output where supported (station names are Chinese)."""
    for stream in (sys.stdout, sys.stderr):
        try:
            if stream.encoding is None or stream.encoding.lower().replace("-", "") != "utf8":
                stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    _configure_stdio()
    args = parse_args(argv)

    try:
        network = SubwayNetwork()
    except (DataLoadError, OSError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = check_integrity(network)
        print(report.render())
        return 0 if report.ok else 1

    preferred = []
    for raw in parse_preferences(args.line_preference):
        canonical = network.resolve_line_name(raw)
        if canonical is None:
            print(f"Error: unknown line for --line_preference: '{raw}'", file=sys.stderr)
            return 2
        preferred.append(canonical)

    try:
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                                   preferred_lines=preferred)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    return interactive_loop(network, config, args.output_format, args.output_file)
