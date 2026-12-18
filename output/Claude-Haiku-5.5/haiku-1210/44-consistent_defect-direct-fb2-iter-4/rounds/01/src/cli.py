"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import re

from data_loader import DataLoadError
from fare_calculator import Sum_money  # noqa: F401  (re-exported for diagnostics)
from network import SubwayNetwork, _clean
from pathfinding import VALID_MODES, PathfindingConfig
from report import export_to_file, render
from route_service import PathNotFoundError, RouteError, plan_route

FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
MATCH_THRESHOLD = 0.6
EXIT_WORDS = ("q", "quit", "exit")
SEPARATOR_RE = re.compile(r"[;,\uff1b\uff0c]")


class InputFormatError(Exception):
    """The query text does not follow the 'Starting Station; Ending Station' format."""


class UnknownStationError(Exception):
    """A station name could not be matched to any station in the network."""


def _non_negative_int(value):
    """argparse type helper for non-negative integers."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer: {value!r}") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value must not be negative")
    return number


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI)."
    )
    parser.add_argument("--output_file", default=None,
                        help="write query results to this file")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser.parse_args(argv)


def parse_query(text):
    """Split 'Starting Station; Ending Station' (';' or ',' separated) into two names."""
    parts = [_clean(part) for part in SEPARATOR_RE.split(text)]
    if len(parts) != 2 or not all(parts):
        raise InputFormatError(FORMAT_MESSAGE)
    return parts[0], parts[1]


def resolve_station(network, raw_name, role):
    """Map a user-entered station name to an official one.

    Returns:
        (official name, notice or None). Unknown names are matched to the nearest
        station when the similarity is high enough.

    Raises:
        UnknownStationError: if no reasonable match exists.
    """
    official = network.standardize_name(raw_name)
    if official is not None:
        return official, None
    nearest, score = network.find_nearest_station(raw_name)
    if nearest is None or score < MATCH_THRESHOLD:
        raise UnknownStationError(
            f"{role} station '{raw_name}' does not exist, please check the station name"
        )
    notice = (f"Note: {role.lower()} station '{raw_name}' is not an official name; "
              f"matched to nearest station '{nearest}'.")
    return nearest, notice


def resolve_line_preference(network, raw):
    """Map a user-entered line name (e.g. 'Line 1' or '1') to an official line name."""
    text = _clean(raw)
    if text.isdigit():
        text = f"Line {text}"
    lookup = {line.lower(): line for line in network.all_lines()}
    key = text.lower()
    if key in lookup:
        return lookup[key]
    raise ValueError(f"line preference '{raw}' does not match any known line")


def answer_query(network, text, config):
    """Parse, validate and answer one query.

    Returns:
        (RouteResult, list of notice strings)

    Raises:
        InputFormatError, UnknownStationError, ValueError, PathNotFoundError, RouteError
    """
    raw_start, raw_end = parse_query(text)
    start, start_notice = resolve_station(network, raw_start, "Starting")
    end, end_notice = resolve_station(network, raw_end, "Ending")
    if start == end:
        raise ValueError("Starting station cannot be the same as the ending station")
    result = plan_route(network, start, end, config)
    notices = [n for n in (start_notice, end_notice) if n]
    return result, notices


def run_interactive(network, config, args):
    """Run the continuous query loop until the user quits."""
    print("Beijing Subway Fare Calculation System")
    print("Enter 'Starting Station; Ending Station' to query, or 'q' to quit.")
    first_write = True
    while True:
        try:
            text = input("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        stripped = text.strip()
        if not stripped:
            continue
        if stripped.lower() in EXIT_WORDS:
            break
        try:
            result, notices = answer_query(network, stripped, config)
        except (InputFormatError, UnknownStationError, ValueError,
                PathNotFoundError, RouteError) as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # last-resort guard so the session keeps running
            print(f"Unexpected error while answering the query: {exc}")
            continue

        for notice in notices:
            print(notice)
        rendered = render(result, args.format)
        print(rendered)

        if args.output_file:
            try:
                export_to_file(rendered, args.output_file, append=not first_write)
                first_write = False
            except OSError as exc:
                print(f"Error: cannot write output file '{args.output_file}': {exc}")
    print("Goodbye.")


def main(argv=None):
    """Entry point. Returns the process exit code."""
    args = parse_args(argv)
    try:
        network = SubwayNetwork()
    except DataLoadError as exc:
        print(f"Error: {exc}")
        return 1

    if args.check_data:
        report = network.check_integrity()
        print(report.format())
        return 0 if report.ok else 1

    preferred = []
    if args.line_preference:
        try:
            preferred = [resolve_line_preference(network, args.line_preference)]
        except ValueError as exc:
            print(f"Error: {exc}")
            return 2

    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except ValueError as exc:
        print(f"Error: {exc}")
        return 2

    run_interactive(network, config, args)
    return 0
