"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import re
import sys

from data_loader import DATA_FILE_PATH, load_subway_data
from data_manager import check_integrity
from network import StationNotFoundError, SubwayNetwork
from path_report import render_json, render_text
from pathfinding import VALID_MODES, NoPathError, PathfindingConfig, ShortestPath

FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
# Accepts ';' and ',' (ASCII and full-width) as the separator.
SEPARATOR_PATTERN = re.compile(r"[;,\uff1b\uff0c]")
EXIT_COMMANDS = ("exit", "quit", "q")
HELP_COMMANDS = ("help", "?")

HELP_TEXT = """Enter a query in the form:  Starting Station; Ending Station
Commands:
  help     show this help
  exit     quit the program (also: quit, q)
Options set on the command line (--mode, --max_transfers, --line_preference,
--format, --output_file) apply to every query."""


class QueryError(Exception):
    """A user-facing error raised while handling a query."""


class InputFormatError(QueryError):
    """The query text does not follow the 'Starting Station; Ending Station' format."""


def _non_negative_int(value):
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid integer value: {value!r}") from None
    if number < 0:
        raise argparse.ArgumentTypeError("value must be non-negative")
    return number


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI)."
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="append query results to this file",
    )
    parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="output format (default: text)",
    )
    parser.add_argument(
        "--mode",
        choices=list(VALID_MODES),
        default="shortest_distance",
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
        help="preferred line(s), e.g. 'Line 1' (comma-separated for several)",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="run the data integrity check and exit",
    )
    return parser.parse_args(argv)


def parse_line_preference(value):
    """Split a comma-separated line preference string into a list of names."""
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def parse_query(text):
    """Split a query into (starting station text, ending station text).

    Raises:
        InputFormatError: If the text does not contain exactly two non-empty parts.
    """
    parts = [part.strip() for part in SEPARATOR_PATTERN.split(text)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise InputFormatError(FORMAT_MESSAGE)
    return parts[0], parts[1]


def _resolve_station(network, raw, label, notices):
    try:
        name, exact = network.resolve_station(raw)
    except StationNotFoundError:
        raise QueryError(
            f"{label} station '{raw}' does not exist, please check the station name"
        ) from None
    if not exact:
        notices.append(
            f"Note: {label.lower()} station '{raw}' was matched to the nearest station '{name}'."
        )
    return name


def resolve_query(network, text):
    """Validate a query and resolve both station names.

    Returns:
        tuple (start, end, notices)

    Raises:
        QueryError: On format, existence or logical errors.
    """
    raw_start, raw_end = parse_query(text)
    notices = []
    start = _resolve_station(network, raw_start, "Starting", notices)
    end = _resolve_station(network, raw_end, "Ending", notices)
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")
    return start, end, notices


def run_query(network, text, config):
    """Execute one query and return ``(route, query_info, notices)``."""
    start, end, notices = resolve_query(network, text)
    try:
        path_finder = ShortestPath(network.graph, network.number_of(start), config)
        route = path_finder.route_to(network.number_of(end))
    except NoPathError as exc:
        raise QueryError(f"no route found from '{start}' to '{end}' ({exc})") from None
    query_info = {
        "start": start,
        "end": end,
        "mode": config.mode,
        "max_transfers": config.max_transfers,
        "line_preference": list(config.preferred_lines),
    }
    return route, query_info, notices


def render_result(route, network, query_info, fmt):
    """Render a route in the requested format ('text' or 'json')."""
    if fmt == "json":
        return render_json(route, network, query_info)
    return render_text(route, network, query_info)


def write_to_file(path, content):
    """Append content to an output file."""
    try:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(content + "\n\n")
    except OSError as exc:
        raise QueryError(f"cannot write output file '{path}': {exc}") from None


def run_interactive(network, config, fmt, output_file, input_func=input, output=print):
    """Run the continuous query loop until the user exits.

    Returns:
        int: Process exit code (0).
    """
    output(
        "Beijing Subway fare calculator. Enter 'Starting Station; Ending Station' "
        "(type 'help' for help, 'exit' to quit)."
    )
    while True:
        try:
            raw = input_func("> ")
        except (EOFError, KeyboardInterrupt):
            output("")
            break
        text = raw.strip()
        if not text:
            continue
        lowered = text.lower()
        if lowered in EXIT_COMMANDS:
            break
        if lowered in HELP_COMMANDS:
            output(HELP_TEXT)
            continue
        try:
            route, query_info, notices = run_query(network, text, config)
            for notice in notices:
                output(notice)
            content = render_result(route, network, query_info, fmt)
        except QueryError as exc:
            output(f"Error: {exc}")
            continue
        except Exception as exc:  # broad catch keeps the session alive
            output(f"Error: unexpected failure while calculating the route or fare: {exc}")
            continue
        output(content)
        if output_file:
            try:
                write_to_file(output_file, content)
            except QueryError as exc:
                output(f"Error: {exc}")
    return 0


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    args = parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except (OSError, ValueError) as exc:
        print(f"Error: failed to load subway data from '{DATA_FILE_PATH}': {exc}", file=sys.stderr)
        return 1
    try:
        network = SubwayNetwork(data)
    except (KeyError, TypeError, ValueError) as exc:
        print(f"Error: subway data is malformed: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = check_integrity(data, network)
        text = report.render()
        print(text)
        if args.output_file:
            try:
                write_to_file(args.output_file, text)
            except QueryError as exc:
                print(f"Error: {exc}", file=sys.stderr)
        return 0 if report.ok else 1

    preferred = parse_line_preference(args.line_preference)
    known_lines = set(network.line_names())
    for line in preferred:
        if line not in known_lines:
            print(f"Warning: line '{line}' is not in the dataset; the preference has no effect.")

    try:
        config = PathfindingConfig(args.mode, args.max_transfers, preferred)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    return run_interactive(network, config, args.format, args.output_file)
