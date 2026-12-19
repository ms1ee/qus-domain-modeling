"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import sys

from fare_calculator import FareCalculationError
from network import SubwayNetwork
from pathfinding import (
    MODE_SHORTEST_DISTANCE,
    VALID_MODES,
    PathfindingConfig,
    PathNotFoundError,
)
from reporter import build_report, render_json, render_text, write_report
from route_planner import plan_route

FORMAT_ERROR = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_WORDS = ("exit", "quit", "q")


class QueryError(Exception):
    """Raised for invalid user input."""


def _non_negative_int(text):
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError("must be an integer") from None
    if value < 0:
        raise argparse.ArgumentTypeError("must be a non-negative integer")
    return value


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (interactive CLI)."
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), e.g. 'Line 1' (comma separated for several)")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser.parse_args(argv)


def parse_query(text):
    """Split 'Starting Station; Ending Station' into two raw names."""
    parts = text.split(";")
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise QueryError(FORMAT_ERROR)
    return parts[0].strip(), parts[1].strip()


def answer_query(network, text, config):
    """Validate a query string and return the built route report."""
    start_raw, end_raw = parse_query(text)
    start = network.standardize_station_name(start_raw)
    if start is None:
        raise QueryError(
            f"Starting station '{start_raw}' does not exist, please check the station name"
        )
    end = network.standardize_station_name(end_raw)
    if end is None:
        raise QueryError(
            f"Ending station '{end_raw}' does not exist, please check the station name"
        )
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")
    result = plan_route(network, start, end, config)
    return build_report(result)


def _render(report, output_format, compact=False):
    if output_format == "json":
        return render_json(report, compact=compact)
    return render_text(report)


def run_check(network):
    """Print integrity check results; return a process exit code."""
    problems = network.check_integrity()
    if not problems:
        print("Data integrity check passed: no problems found.")
        return 0
    for message in problems:
        print(message)
    errors = sum(1 for message in problems if message.startswith("ERROR"))
    print(f"Data check finished: {errors} error(s), {len(problems) - errors} warning(s).")
    return 1 if errors else 0


def run_interactive(network, args, config):
    """Run the continuous query loop until the user exits."""
    print("Beijing Subway fare calculator")
    print("Enter a query as 'Starting Station; Ending Station' (or 'exit' to quit).")
    while True:
        try:
            line = input("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = line.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break

        try:
            report = answer_query(network, text, config)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except PathNotFoundError as exc:
            print(f"Path error: {exc}")
            continue
        except FareCalculationError as exc:
            print(f"Fare calculation error: {exc}")
            continue
        except (KeyError, ValueError) as exc:
            print(f"Calculation error: {exc}")
            continue

        print(_render(report, args.format))
        if args.output_file:
            try:
                if args.format == "json":
                    write_report(_render(report, "json", compact=True), args.output_file)
                else:
                    write_report(_render(report, "text") + "\n", args.output_file)
            except OSError as exc:
                print(f"Could not write output file: {exc}")
    return 0


def main(argv=None):
    args = parse_args(argv)
    try:
        network = SubwayNetwork()
    except (OSError, ValueError) as exc:
        print(f"Failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_check(network)

    preferred = []
    if args.line_preference:
        preferred = [item.strip() for item in args.line_preference.split(",") if item.strip()]
        known = set(network.get_line_names())
        for line in preferred:
            if line not in known:
                print(f"Warning: line '{line}' is not in the network; preference has no effect.")

    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except ValueError as exc:
        print(f"Invalid configuration: {exc}", file=sys.stderr)
        return 1

    return run_interactive(network, args, config)
