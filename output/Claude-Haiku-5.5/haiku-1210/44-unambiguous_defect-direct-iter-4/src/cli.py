"""Command-line interface for the Beijing Subway fare calculation system.

The CLI supports one-shot configuration through command-line arguments and an
interactive continuous-query session on standard input/output.
"""

import argparse
import re
import sys

from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from integrity import run_integrity_check
from path_report import append_report, format_json, format_text
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES
from query_service import QueryError, QueryService, parse_line_preference
from subway_network import SubwayNetwork

INPUT_FORMAT_MESSAGE = (
    "Input format incorrect, please use 'Starting Station; Ending Station' format"
)
PROMPT = "\nEnter query 'Starting Station; Ending Station' (or 'help', 'quit'): "
HELP_TEXT = """
Beijing Subway fare calculator
  Query format : Starting Station; Ending Station   (also accepts ',' separators)
  help         : show this help text
  mode <name>  : change query mode (shortest_distance, least_transfer, comprehensive)
  format <name>: change output format (text, json)
  transfers <n>: set maximum transfers (use 'transfers none' to remove the limit)
  quit         : leave the program
""".strip("\n")

_SEPARATOR_RE = re.compile(r"[;\uff1b,\uff0c]")
_QUIT_WORDS = ("quit", "exit", "q")


class QueryInputError(Exception):
    """Raised when the user's query line cannot be parsed."""


class SessionOptions:
    """Mutable options that govern each query in an interactive session."""

    def __init__(self, mode, output_format, max_transfers, line_preference, output_file):
        self.mode = mode
        self.output_format = output_format
        self.max_transfers = max_transfers
        self.line_preference = line_preference
        self.output_file = output_file


def parse_query_text(text):
    """Split a 'Starting Station; Ending Station' line into two station names.

    Raises QueryInputError when the format is not satisfied.
    """
    parts = [part.strip() for part in _SEPARATOR_RE.split(text)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise QueryInputError(INPUT_FORMAT_MESSAGE)
    return parts[0], parts[1]


def render_summary(summary, output_format):
    """Render a path summary as console text or JSON."""
    if output_format == "json":
        return format_json(summary)
    return format_text(summary)


def _non_negative_int(value):
    """argparse type helper accepting non-negative integers."""
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError(f"expected a non-negative integer, got '{value}'")
    if number < 0:
        raise argparse.ArgumentTypeError(f"expected a non-negative integer, got '{value}'")
    return number


def _handle_command(text, options, writer):
    """Process session commands. Returns True when the input was a command."""
    lowered = text.lower()
    if lowered in ("help", "?"):
        writer(HELP_TEXT)
        return True
    if lowered.startswith("mode "):
        value = text[5:].strip()
        if value not in VALID_MODES:
            writer(f"Error: mode must be one of: {', '.join(VALID_MODES)}")
        else:
            options.mode = value
            writer(f"Query mode set to '{value}'")
        return True
    if lowered.startswith("format "):
        value = text[7:].strip().lower()
        if value not in ("text", "json"):
            writer("Error: format must be 'text' or 'json'")
        else:
            options.output_format = value
            writer(f"Output format set to '{value}'")
        return True
    if lowered.startswith("transfers "):
        value = text[10:].strip().lower()
        if value in ("none", "unlimited"):
            options.max_transfers = None
            writer("Maximum transfers limit removed")
        else:
            try:
                options.max_transfers = _non_negative_int(value)
                writer(f"Maximum transfers set to {options.max_transfers}")
            except argparse.ArgumentTypeError as exc:
                writer(f"Error: {exc}")
        return True
    return False


def run_session(service, options, reader=input, writer=print):
    """Run the continuous query loop. Returns the process exit code."""
    writer(HELP_TEXT)
    while True:
        try:
            raw = reader(PROMPT)
        except (EOFError, KeyboardInterrupt):
            writer("")
            return 0

        text = (raw or "").strip()
        if not text:
            continue
        if text.lower() in _QUIT_WORDS:
            return 0
        if _handle_command(text, options, writer):
            continue

        try:
            start_name, end_name = parse_query_text(text)
        except QueryInputError as exc:
            writer(f"Error: {exc}")
            continue

        try:
            summary = service.query(
                start_name,
                end_name,
                mode=options.mode,
                max_transfers=options.max_transfers,
                line_preference=options.line_preference,
            )
        except QueryError as exc:
            writer(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: never let one query kill the session
            writer(f"Error: unexpected failure while calculating the route ({exc})")
            continue

        try:
            report = render_summary(summary, options.output_format)
        except Exception as exc:
            writer(f"Error: failed to render the result ({exc})")
            continue

        writer(report)

        if options.output_file:
            try:
                append_report(report, options.output_file)
                writer(f"Result appended to {options.output_file}")
            except OSError as exc:
                writer(f"Error: could not write output file: {exc}")


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway shortest-path and fare calculator.",
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="append query results to this file",
    )
    parser.add_argument(
        "--format",
        dest="output_format",
        choices=["text", "json"],
        default="text",
        help="output format (default: text)",
    )
    parser.add_argument(
        "--mode",
        choices=list(VALID_MODES),
        default=MODE_SHORTEST_DISTANCE,
        help="path query mode (default: shortest_distance)",
    )
    parser.add_argument(
        "--max_transfers",
        type=_non_negative_int,
        default=None,
        help="maximum number of transfers allowed",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help="preferred line(s), e.g. 'Line 1' (comma separated for several)",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="run the data integrity check and exit",
    )
    return parser


def main(argv=None):
    """Program entry point. Returns an exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
        network = SubwayNetwork(data)
    except (DataLoadError, ValueError, OSError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = run_integrity_check(network)
        print(report.format())
        return 0 if report.ok else 1

    service = QueryService(network)

    if args.line_preference:
        try:
            parse_line_preference(network, args.line_preference)
        except QueryError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2

    options = SessionOptions(
        mode=args.mode,
        output_format=args.output_format,
        max_transfers=args.max_transfers,
        line_preference=args.line_preference,
        output_file=args.output_file,
    )
    return run_session(service, options)


if __name__ == "__main__":
    sys.exit(main())
