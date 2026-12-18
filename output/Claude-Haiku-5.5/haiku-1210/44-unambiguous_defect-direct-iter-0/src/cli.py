"""Command-line interface for the Beijing Subway fare calculation system.

Usage examples:
    python main.py                                  # interactive mode
    python main.py "西单; 国贸" --format json       # single query
    python main.py --check_data                     # data integrity check
"""

import argparse
import sys

from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from network import LineNotFoundError, NetworkError, StationNotFoundError, SubwayNetwork
from pathfinding import VALID_MODES
from report import format_json_report, format_text_report, write_report
from route_service import RouteError, query_route

SEPARATORS = (";", "；", ",", "，")
INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_WORDS = ("q", "quit", "exit")

WELCOME_TEXT = (
    "Beijing Subway Fare Calculator\n"
    "Enter 'Starting Station; Ending Station' to query a route (type 'help' for help, 'q' to quit)."
)

HELP_TEXT = """Commands:
  <start>; <end>   Query the best route between two stations
                   (separators: ';' ',' or their full-width forms)
  help             Show this help text
  q / quit / exit  Leave the program

Modes (--mode): shortest_distance, least_transfer, comprehensive
Options: --max_transfers N, --line_preference "Line 1", --format text|json,
         --output_file PATH (results are appended to the file)"""


class QueryInputError(Exception):
    """Raised when user input is invalid or refers to unknown stations."""


class InputFormatError(QueryInputError):
    """Raised when a query string does not follow the 'Start; End' format."""


def parse_query(text):
    """Split a query string into ``(start, end)`` station texts.

    Raises:
        InputFormatError: if the separator is missing, repeated, or a station is empty.
    """
    stripped = text.strip()
    separator_count = sum(stripped.count(sep) for sep in SEPARATORS)
    if separator_count != 1:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    separator = next(sep for sep in SEPARATORS if sep in stripped)
    start_text, end_text = (part.strip() for part in stripped.split(separator, 1))
    if not start_text or not end_text:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    return start_text, end_text


def _station_not_found_message(role, name, suggestions):
    message = f"{role} station '{name}' does not exist, please check the station name"
    if suggestions:
        message += f". Did you mean: {', '.join(suggestions)}?"
    return message


def validate_stations(network, start_text, end_text):
    """Standardise and validate the two station names.

    Returns:
        tuple: official ``(start, end)`` station names.

    Raises:
        QueryInputError: for unknown stations or identical start and end.
    """
    try:
        start = network.resolve_station(start_text)
    except StationNotFoundError as exc:
        raise QueryInputError(_station_not_found_message("Starting", start_text, exc.suggestions))
    try:
        end = network.resolve_station(end_text)
    except StationNotFoundError as exc:
        raise QueryInputError(_station_not_found_message("Ending", end_text, exc.suggestions))
    if start == end:
        raise QueryInputError("Starting station cannot be the same as the ending station")
    return start, end


def _non_negative_int(value):
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError(f"invalid integer value: {value!r}")
    if number < 0:
        raise argparse.ArgumentTypeError("must be a non-negative integer")
    return number


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation system (CLI).",
    )
    parser.add_argument(
        "query", nargs="?", default=None,
        help="optional single query 'Starting Station; Ending Station'; omit for interactive mode",
    )
    parser.add_argument(
        "--output_file", default=None,
        help="append query results to this file (JSON results are written as JSON lines)",
    )
    parser.add_argument(
        "--format", choices=("text", "json"), default="text",
        help="output format (default: text)",
    )
    parser.add_argument(
        "--mode", choices=VALID_MODES, default="shortest_distance",
        help="path query mode (default: shortest_distance)",
    )
    parser.add_argument(
        "--max_transfers", type=_non_negative_int, default=None,
        help="maximum number of transfers allowed",
    )
    parser.add_argument(
        "--line_preference", default=None,
        help="preferred line, e.g. 'Line 1'",
    )
    parser.add_argument(
        "--check_data", action="store_true",
        help="run the data integrity check and exit",
    )
    return parser


def run_integrity_check(network, out):
    """Print the integrity report and return a process exit code."""
    report = network.check_integrity()
    print("Data integrity check", file=out)
    print("=" * 40, file=out)
    for section, title in (("errors", "Errors"), ("warnings", "Warnings"), ("info", "Information")):
        messages = report[section]
        print(f"{title} ({len(messages)}):", file=out)
        for message in messages:
            print(f"  - {message}", file=out)
    print("-" * 40, file=out)
    status = "FAILED" if report["errors"] else "PASSED"
    print(
        f"Result: {status} ({len(report['errors'])} error(s), {len(report['warnings'])} warning(s))",
        file=out,
    )
    return 1 if report["errors"] else 0


def run_query(network, text, options, out, err):
    """Process one query string and emit the result.

    Returns:
        bool: True if the query succeeded.
    """
    try:
        start_text, end_text = parse_query(text)
        start, end = validate_stations(network, start_text, end_text)
        result = query_route(
            network,
            start,
            end,
            mode=options.mode,
            max_transfers=options.max_transfers,
            line_preference=options.line_preference,
        )
    except QueryInputError as exc:
        print(f"Error: {exc}", file=err)
        return False
    except RouteError as exc:
        print(f"Error: {exc}", file=err)
        return False
    except (NetworkError, ValueError, TypeError) as exc:
        print(f"Error: failed to calculate route: {exc}", file=err)
        return False
    except Exception as exc:  # last-resort guard so the session keeps running
        print(f"Error: unexpected failure while processing query: {exc}", file=err)
        return False

    if options.format == "json":
        print(format_json_report(result, indent=2), file=out)
    else:
        print(format_text_report(result), file=out)

    if options.output_file:
        try:
            if options.format == "json":
                content = format_json_report(result, indent=None)
            else:
                content = format_text_report(result) + "\n"
            write_report(content, options.output_file, append=True)
            print(f"Result written to {options.output_file}", file=out)
        except OSError as exc:
            print(f"Error: cannot write output file '{options.output_file}': {exc}", file=err)
            return False
    return True


def interactive_loop(network, options, prompt_func, out, err):
    """Run the continuous query loop until the user quits or input ends."""
    print(WELCOME_TEXT, file=out)
    while True:
        try:
            raw = prompt_func("Query> ")
        except (EOFError, KeyboardInterrupt):
            print(file=out)
            break
        text = (raw or "").strip()
        if not text:
            continue
        lowered = text.lower()
        if lowered in EXIT_WORDS:
            break
        if lowered in ("help", "?"):
            print(HELP_TEXT, file=out)
            continue
        run_query(network, text, options, out, err)
    print("Goodbye.", file=out)


def main(argv=None, prompt_func=None, out=None, err=None):
    """Entry point for the CLI.

    Args:
        argv: argument list (defaults to ``sys.argv[1:]``).
        prompt_func: function used to read interactive input (defaults to ``input``).
        out: text stream for normal output (defaults to ``sys.stdout``).
        err: text stream for error output (defaults to ``sys.stderr``).

    Returns:
        int: process exit code.
    """
    out = out or sys.stdout
    err = err or sys.stderr
    prompt_func = prompt_func or input

    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
        network = SubwayNetwork.from_data(data)
    except (DataLoadError, NetworkError, KeyError, TypeError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=err)
        return 1

    if args.check_data:
        return run_integrity_check(network, out)

    canonical_line = None
    if args.line_preference:
        try:
            canonical_line = network.resolve_line(args.line_preference)
        except LineNotFoundError as exc:
            message = str(exc)
            if exc.suggestions:
                message += f". Did you mean: {', '.join(exc.suggestions)}?"
            print(f"Error: {message}", file=err)
            return 2

    options = argparse.Namespace(
        mode=args.mode,
        max_transfers=args.max_transfers,
        line_preference=canonical_line,
        output_file=args.output_file,
        format=args.format,
    )

    if args.query is not None:
        ok = run_query(network, args.query, options, out, err)
        return 0 if ok else 1

    interactive_loop(network, options, prompt_func, out, err)
    return 0
