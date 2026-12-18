"""Command-line interface: argument parsing, input validation and continuous queries."""

import argparse
import sys

import reporter
from data_loader import DataLoadError
from integrity import DataIntegrityChecker
from network import SubwayNetwork
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig
from planner import FareError, NoRouteError, plan_route

INPUT_FORMAT_ERROR = "Input format incorrect, please use 'Starting Station; Ending Station' format"
SAME_STATION_ERROR = "Starting station cannot be the same as the ending station"
PROMPT = "Enter query ('Starting Station; Ending Station', or 'quit' to exit): "
EXIT_COMMANDS = ("quit", "exit", "q")


class QueryInputError(Exception):
    """Raised when user input is malformed or logically invalid."""


def build_arg_parser():
    """Create the argument parser for the command line interface."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation system (CLI).",
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="append query results to this file instead of only printing them",
    )
    parser.add_argument(
        "--format",
        dest="output_format",
        choices=reporter.SUPPORTED_FORMATS,
        default=reporter.FORMAT_TEXT,
        help="output format: text or json (default: text)",
    )
    parser.add_argument(
        "--mode",
        choices=VALID_MODES,
        default=MODE_SHORTEST_DISTANCE,
        help="path query mode (default: shortest_distance)",
    )
    parser.add_argument(
        "--max_transfers",
        type=int,
        default=None,
        help="maximum number of allowed line transfers",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help="preferred line(s), e.g. 'Line 1' or comma-separated 'Line 1,Line 2'",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="run the data integrity check and exit",
    )
    return parser


def parse_query(text):
    """Split 'Starting Station; Ending Station' into two stripped names."""
    if not isinstance(text, str) or text.count(";") != 1:
        raise QueryInputError(INPUT_FORMAT_ERROR)
    start, end = [part.strip() for part in text.split(";")]
    if not start or not end:
        raise QueryInputError(INPUT_FORMAT_ERROR)
    return start, end


def validate_query(network, start, end):
    """Standardise station names and check the logical constraints of a query."""
    std_start = network.resolve_station_name(start)
    if std_start is None:
        raise QueryInputError(
            f"Starting station '{start}' does not exist, please check the station name"
        )
    std_end = network.resolve_station_name(end)
    if std_end is None:
        raise QueryInputError(
            f"Ending station '{end}' does not exist, please check the station name"
        )
    if std_start == std_end:
        raise QueryInputError(SAME_STATION_ERROR)
    return std_start, std_end


def resolve_preferences(network, raw):
    """Resolve a comma-separated line preference string to official line names.

    Returns (resolved_line_names, warnings).
    """
    if not raw:
        return [], []
    resolved = []
    warnings = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        line = network.resolve_line_name(part)
        if line is None:
            warnings.append(f"Line preference '{part}' does not exist and will be ignored")
        elif line not in resolved:
            resolved.append(line)
    return resolved, warnings


def process_query(network, config, text, output_format):
    """Answer one query and return the rendered report.

    Raises QueryInputError, NoRouteError, FareError or ValueError on failure.
    """
    start, end = parse_query(text)
    std_start, std_end = validate_query(network, start, end)
    result = plan_route(network, std_start, std_end, config)
    return reporter.render_report(result, output_format)


def handle_query(network, config, text, output_format, output_file, out, err):
    """Process one query, printing or saving the result and reporting errors."""
    try:
        content = process_query(network, config, text, output_format)
    except QueryInputError as exc:
        err(str(exc))
        return False
    except NoRouteError as exc:
        err(str(exc))
        return False
    except FareError as exc:
        err(f"Fare calculation error: {exc}")
        return False
    except ValueError as exc:
        err(f"Path calculation error: {exc}")
        return False
    except Exception as exc:  # last-resort guard to keep the query loop alive
        err(f"Unexpected error while answering the query: {exc}")
        return False

    if output_file:
        try:
            reporter.write_report(content, output_file)
        except OSError as exc:
            err(str(exc))
            return False
        out(content)
        out(f"Report appended to {output_file}")
    else:
        out(content)
    return True


def run_interactive(network, config, output_format, output_file,
                    input_func=input, out=print, err=None):
    """Run the continuous query loop until the user quits or input ends."""
    if err is None:
        err = lambda message: print(message, file=sys.stderr)  # noqa: E731
    out("Beijing Subway fare calculator. Type 'quit' to exit.")
    while True:
        try:
            text = input_func(PROMPT)
        except (EOFError, KeyboardInterrupt):
            out("")
            break
        if text is None:
            break
        stripped = text.strip()
        if stripped.lower() in EXIT_COMMANDS:
            break
        if not stripped:
            err(INPUT_FORMAT_ERROR)
            continue
        handle_query(network, config, stripped, output_format, output_file, out, err)
    return 0


def main(argv=None):
    """Entry point of the command line program. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        network = SubwayNetwork()
    except (DataLoadError, ValueError, KeyError, TypeError) as exc:
        print(f"Failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        checker = DataIntegrityChecker()
        passed = checker.run(network)
        print(checker.report())
        return 0 if passed else 1

    preferences, warnings = resolve_preferences(network, args.line_preference)
    for warning in warnings:
        print(f"Warning: {warning}", file=sys.stderr)

    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferences,
        )
    except ValueError as exc:
        parser.error(str(exc))
        return 2

    return run_interactive(network, config, args.output_format, args.output_file)
