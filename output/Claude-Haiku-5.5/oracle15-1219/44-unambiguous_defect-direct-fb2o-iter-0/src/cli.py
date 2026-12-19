"""Command-line interface for the Beijing Subway fare calculator.

Runs an interactive loop that accepts "Starting Station; Ending Station"
queries until the user types ``q``. Command-line arguments control the output
format, output file, path mode, transfer limit, line preference and data
checking.
"""

import argparse
import json
import re
import sys

from data_checker import check_data_integrity
from pathfinding import DEFAULT_MAX_TRANSFERS, MODE_COMPREHENSIVE, VALID_MODES
from query_service import RouteQueryError, query_route
from report import format_result
from subway_network import SubwayNetwork

# Accepted separators between the starting and ending station.
SEPARATOR_PATTERN = re.compile(r"[;；,，]")
EXIT_WORDS = ("q", "quit", "exit")
PROMPT = "Enter 'Starting Station; Ending Station' (or 'q' to quit): "


class InputFormatError(ValueError):
    """Raised when the user input does not match the expected format."""


class CLIValidationError(ValueError):
    """Raised when the user input refers to invalid stations or is illogical."""


def non_negative_int(value):
    """argparse type: parse a non-negative integer."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: '{value}'") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value must not be negative")
    return number


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation system (interactive CLI).",
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file (JSON results are written as JSON Lines)")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_COMPREHENSIVE,
                        help="path query mode (default: comprehensive)")
    parser.add_argument("--max_transfers", type=non_negative_int, default=DEFAULT_MAX_TRANSFERS,
                        help=f"maximum number of transfers (default: {DEFAULT_MAX_TRANSFERS})")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), e.g. \"Line 1\"; separate several with commas")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity checks and exit")
    return parser


def parse_line_preference(value):
    """Split a comma-separated line preference string into a list of names."""
    if not value:
        return []
    return [part.strip() for part in re.split(r"[,，]", value) if part.strip()]


def parse_query_input(text):
    """Split user input into ``(start, end)`` station names.

    Raises:
        InputFormatError: If the input does not contain exactly two non-empty parts.
    """
    parts = [part.strip() for part in SEPARATOR_PATTERN.split(text)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise InputFormatError(
            "Input format incorrect, please use 'Starting Station; Ending Station' format")
    return parts[0], parts[1]


def validate_stations(network, start_raw, end_raw):
    """Verify both stations exist and are different; return official names.

    Raises:
        CLIValidationError: With a user-friendly message on any failure.
    """
    start = network.resolve_station_or_none(start_raw) if hasattr(network, "resolve_station_or_none") \
        else _resolve_or_none(network, start_raw)
    if start is None:
        raise CLIValidationError(
            f"Starting station '{start_raw}' does not exist, please check the station name")
    end = _resolve_or_none(network, end_raw)
    if end is None:
        raise CLIValidationError(
            f"Ending station '{end_raw}' does not exist, please check the station name")
    if start == end:
        raise CLIValidationError("Starting station cannot be the same as the ending station")
    return start, end


def _resolve_or_none(network, raw):
    """Return the official station name for ``raw`` or None."""
    try:
        return network.resolve_station(raw)
    except LookupError:
        return None


def run_single_query(network, start_raw, end_raw, args):
    """Validate the input and run one route query using the parsed arguments."""
    start, end = validate_stations(network, start_raw, end_raw)
    return query_route(
        network,
        start,
        end,
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=args.preferred_lines,
    )


def emit_result(result, args, out_stream):
    """Print a result and optionally append it to the output file."""
    rendered = format_result(result, args.format)
    print(rendered, file=out_stream)
    if args.output_file:
        if args.format == "json":
            record = format_result(result, "json", compact=True)
        else:
            record = rendered
        with open(args.output_file, "a", encoding="utf-8") as fh:
            fh.write(record + "\n")


def run_interactive(network, args, in_stream, out_stream):
    """Run the continuous query loop until the user quits or input ends."""
    print("Beijing Subway Fare Calculator", file=out_stream)
    print("Type 'q' to quit.", file=out_stream)
    while True:
        out_stream.write(PROMPT)
        out_stream.flush()
        line = in_stream.readline()
        if line == "":  # end of input
            print(file=out_stream)
            break
        text = line.strip()
        if not text:
            continue
        if text.casefold() in EXIT_WORDS:
            break
        try:
            start_raw, end_raw = parse_query_input(text)
            result = run_single_query(network, start_raw, end_raw, args)
        except (InputFormatError, CLIValidationError, RouteQueryError) as exc:
            print(str(exc), file=out_stream)
            continue
        except Exception as exc:  # defensive: never let one query kill the session
            print(f"Unexpected error while calculating the route: {exc}", file=out_stream)
            continue
        try:
            emit_result(result, args, out_stream)
        except OSError as exc:
            print(f"Failed to write output file: {exc}", file=out_stream)


def main(argv=None, in_stream=None, out_stream=None):
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    out = out_stream or sys.stdout
    inp = in_stream or sys.stdin

    try:
        network = SubwayNetwork()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        ok, messages = check_data_integrity(network)
        for message in messages:
            print(message, file=out)
        print("Data integrity check passed." if ok else "Data integrity check FAILED.", file=out)
        return 0 if ok else 1

    args.preferred_lines = parse_line_preference(args.line_preference)
    known = {line.casefold() for line in network.lines()}
    for line in args.preferred_lines:
        if line.casefold() not in known:
            print(f"Warning: line preference '{line}' is not a known line", file=out)

    try:
        run_interactive(network, args, inp, out)
    except KeyboardInterrupt:
        print(file=out)
        return 130
    return 0
