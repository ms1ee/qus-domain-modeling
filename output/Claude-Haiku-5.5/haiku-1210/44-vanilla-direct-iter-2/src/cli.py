"""Command-line interface for the Beijing Subway fare calculation system."""

from __future__ import annotations

import argparse
import sys

from data_check import format_check_report, run_data_check
from data_loader import DATA_FILE_PATH, load_subway_data
from models import InvalidInputError, NoRouteError, StationNotFoundError, SubwayError
from network import SubwayNetwork
from path_report import build_summary, export_report, format_json, format_text
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig, plan_route

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2

QUIT_COMMANDS = ("quit", "exit", "q")
FORMAT_ERROR_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (interactive CLI).",
        epilog="Enter queries as 'Starting Station; Ending Station'. Type 'quit' to exit.",
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="export the latest query result to this file (overwritten on each query)",
    )
    parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="output format: text (default) or json",
    )
    parser.add_argument(
        "--mode",
        choices=list(VALID_MODES),
        default=MODE_SHORTEST_DISTANCE,
        help="path query mode (default: shortest_distance)",
    )
    parser.add_argument(
        "--max_transfers",
        type=int,
        default=None,
        help="maximum number of allowed transfers (default: unlimited)",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help="preferred line name, e.g. 'Line 1'",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="run the data integrity check and exit",
    )
    return parser


def parse_query(text: str):
    """Split a 'Starting Station; Ending Station' query into two names.

    Raises:
        InvalidInputError: if the format is wrong or a name is empty.
    """
    normalized = text.replace("\uff1b", ";")  # accept full-width semicolon too
    if normalized.count(";") != 1:
        raise InvalidInputError(FORMAT_ERROR_MESSAGE)
    start, end = (part.strip() for part in normalized.split(";"))
    if not start or not end:
        raise InvalidInputError(FORMAT_ERROR_MESSAGE)
    return start, end


def handle_query(text, network, config, args, out=print):
    """Process one query line and print the result or an error message."""
    try:
        start_input, end_input = parse_query(text)
    except InvalidInputError as exc:
        out(f"Error: {exc}")
        return

    start = network.resolve_station(start_input)
    if start is None:
        out(f"Error: Starting station '{start_input}' does not exist, please check the station name")
        return
    end = network.resolve_station(end_input)
    if end is None:
        out(f"Error: Ending station '{end_input}' does not exist, please check the station name")
        return
    if start == end:
        out("Error: Starting station cannot be the same as the ending station")
        return

    try:
        result = plan_route(network, start, end, config)
    except NoRouteError as exc:
        out(f"Error: {exc}")
        return
    except SubwayError as exc:
        out(f"Error: {exc}")
        return
    except Exception as exc:  # defensive: never crash the interactive loop
        out(f"Error: path calculation failed: {exc}")
        return

    try:
        build_summary(result)
    except Exception as exc:
        out(f"Error: fare calculation failed: {exc}")
        return

    try:
        output = format_json(result) if args.format == "json" else format_text(result)
    except Exception as exc:
        out(f"Error: failed to format result: {exc}")
        return

    out(output)

    if args.output_file:
        try:
            written = export_report(output, args.output_file)
            out(f"Result exported to {written}")
        except OSError as exc:
            out(f"Error: could not write output file: {exc}")


def load_network(path=DATA_FILE_PATH) -> SubwayNetwork:
    """Load the dataset file and build the subway network."""
    return SubwayNetwork(load_subway_data(path))


def main(argv=None) -> int:
    """Program entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        network = load_network()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return EXIT_ERROR

    if args.check_data:
        report = run_data_check(network)
        print(format_check_report(report))
        return EXIT_OK if report.ok else EXIT_ERROR

    if args.max_transfers is not None and args.max_transfers < 0:
        print("Error: --max_transfers must be a non-negative integer", file=sys.stderr)
        return EXIT_USAGE

    preferred = []
    if args.line_preference:
        line = network.resolve_line(args.line_preference)
        if line is None:
            print(f"Error: line '{args.line_preference}' does not exist", file=sys.stderr)
            return EXIT_USAGE
        preferred = [line]

    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except InvalidInputError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return EXIT_USAGE

    print("Beijing Subway Fare Calculation System")
    print("Enter a query as 'Starting Station; Ending Station' (or 'quit' to exit).")

    while True:
        try:
            raw = input("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in QUIT_COMMANDS:
            break
        handle_query(text, network, config, args)

    return EXIT_OK
