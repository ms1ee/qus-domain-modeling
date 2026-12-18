"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import re

from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from data_manager import check_integrity
from fare_calculator import Sum_money
from path_report import build_report, export_report
from pathfinding import (
    MODE_SHORTEST_DISTANCE,
    MODES,
    PathfindingConfig,
    PathNotFoundError,
    find_route,
)
from subway_network import SubwayNetwork, UnknownStationError

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
# Accepts ';' or ',' (and their full-width forms) as the separator.
SEPARATOR_PATTERN = re.compile(r"\s*[;,\uff1b\uff0c]\s*")
QUIT_COMMANDS = {"q", "quit", "exit"}


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        prog="beijing_subway_fare",
        description="Beijing Subway fare calculation and route planning.",
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(MODES), default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), comma-separated, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    args = parser.parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")
    return args


def parse_preferred_lines(value):
    """Split a comma-separated line preference into a list of line names."""
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def parse_query(text):
    """Split 'Starting Station; Ending Station' into two raw station names."""
    parts = SEPARATOR_PATTERN.split(text.strip())
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise ValueError(INPUT_FORMAT_MESSAGE)
    return parts[0], parts[1]


def resolve_station(network, raw, role, out):
    """Resolve a station name, reporting fuzzy matches. Raises UnknownStationError."""
    official, exact = network.resolve(raw)
    if not exact:
        out(f"Note: {role} station '{raw}' is not an exact official name; "
            f"matched to nearest station '{official}'.")
    return official


def process_query(network, text, args, out=print):
    """Handle one query. Returns True on success, False otherwise."""
    try:
        start_raw, end_raw = parse_query(text)
    except ValueError as exc:
        out(str(exc))
        return False

    try:
        start = resolve_station(network, start_raw, "Starting", out)
    except UnknownStationError:
        out(f"Starting station '{start_raw}' does not exist, please check the station name")
        return False
    try:
        end = resolve_station(network, end_raw, "Ending", out)
    except UnknownStationError:
        out(f"Ending station '{end_raw}' does not exist, please check the station name")
        return False

    if start == end:
        out("Starting station cannot be the same as the ending station")
        return False

    preferred = parse_preferred_lines(args.line_preference)
    try:
        config = PathfindingConfig(args.mode, args.max_transfers, preferred)
        route = find_route(network.graph, network.number_to_name,
                           network.number(start), network.number(end), config)
    except PathNotFoundError as exc:
        out(f"No route available: {exc}")
        return False
    except Exception as exc:  # pathfinding safety net
        out(f"Path calculation error: {exc}")
        return False

    try:
        fare = Sum_money(route.distance)
    except Exception as exc:
        out(f"Fare calculation error: {exc}")
        return False

    query = {
        "start": start,
        "end": end,
        "mode": args.mode,
        "max_transfers": args.max_transfers,
        "line_preference": preferred,
    }
    try:
        content = build_report(route, fare, query, args.format)
    except Exception as exc:
        out(f"Report generation error: {exc}")
        return False
    out(content)

    if args.output_file:
        try:
            export_report(content, args.output_file)
        except OSError as exc:
            out(f"Could not write output file: {exc}")
            return False
        out(f"Result appended to {args.output_file}")
    return True


def run_interactive(network, args, input_func=input, out=print):
    """Continuous query loop; returns when the user quits or input ends."""
    out("Beijing Subway fare query. Enter 'Starting Station; Ending Station' "
        "(or 'q' to quit).")
    while True:
        try:
            text = input_func("> ")
        except (EOFError, KeyboardInterrupt):
            out("")
            break
        if not text.strip():
            continue
        if text.strip().lower() in QUIT_COMMANDS:
            break
        try:
            process_query(network, text, args, out)
        except Exception as exc:  # keep the loop alive on unexpected errors
            out(f"Unexpected error: {exc}")


def run_data_check(path, out=print):
    """Run the data integrity check and return an exit code."""
    try:
        data = load_subway_data(path)
    except DataLoadError as exc:
        out(f"Error: {exc}")
        return 1
    report = check_integrity(data)
    out(report.format())
    return 0 if report.ok else 1


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    args = parse_args(argv)

    if args.check_data:
        return run_data_check(DATA_FILE_PATH)

    try:
        network = SubwayNetwork.from_file(DATA_FILE_PATH)
    except DataLoadError as exc:
        print(f"Error: {exc}")
        return 1

    known_lines = set(network.line_names())
    for line in parse_preferred_lines(args.line_preference):
        if line not in known_lines:
            print(f"Warning: line '{line}' is not in the network; the preference has no effect for it.")

    run_interactive(network, args)
    return 0
