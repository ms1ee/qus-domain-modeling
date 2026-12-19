"""Command-line interface of the Beijing Subway fare calculation system.

Supports one-shot queries (``--query``) and an interactive continuous-query
loop. Results can be printed as text or JSON and optionally written to a file.
"""

import argparse
import re
import sys

from network import SubwayNetwork
from pathfinding import MODES, PathfindingConfig
from path_report import render
from route_service import RouteError, find_route

SEPARATOR_PATTERN = re.compile(r"[;；,，]")
EXIT_WORDS = ("q", "quit", "exit")
HELP_WORDS = ("help", "?")
FORMAT_ERROR = "Input format incorrect, please use 'Starting Station; Ending Station' format"

HELP_TEXT = """Enter a query in the form 'Starting Station; Ending Station'.
Accepted separators: ';' ',' (full-width forms also accepted).
Commands: 'help' shows this text, 'quit' (or 'q') exits."""


def build_parser():
    """Create the argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (shortest path + fare)."
    )
    parser.add_argument("--output_file", default=None,
                        help="Write query results to this file")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="Output format (default: text)")
    parser.add_argument("--mode", choices=MODES, default="shortest_distance",
                        help="Path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="Maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line(s), e.g. 'Line 1' (comma separated for several)")
    parser.add_argument("--check_data", action="store_true",
                        help="Run the data integrity check and exit")
    parser.add_argument("--query", default=None,
                        help="Run a single query 'Starting Station; Ending Station' and exit")
    return parser


def _non_negative_int(text):
    """argparse type: parse a non-negative integer."""
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{text}' is not an integer")
    if value < 0:
        raise argparse.ArgumentTypeError("value must be non-negative")
    return value


def parse_query(text):
    """Split a 'Start; End' input into two raw station names.

    Raises:
        ValueError: If the input does not contain exactly two non-empty parts.
    """
    parts = [part.strip() for part in SEPARATOR_PATTERN.split(text)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise ValueError(FORMAT_ERROR)
    return parts[0], parts[1]


def parse_line_preference(text):
    """Turn the --line_preference argument into a list of line names."""
    if not text:
        return []
    return [item.strip() for item in text.split(",") if item.strip()]


def _answer(network, text, config, args, state):
    """Process one query string: compute, print and optionally export.

    Returns:
        True on success, False if an error was reported.
    """
    try:
        start, end = parse_query(text)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return False

    try:
        result = find_route(network, start, end, config)
    except RouteError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return False
    except Exception as exc:  # defensive: unexpected path calculation failure
        print(f"Error: unexpected failure while calculating the path: {exc}", file=sys.stderr)
        return False

    try:
        output = render(result, args.format)
    except Exception as exc:
        print(f"Error: failed to format the result: {exc}", file=sys.stderr)
        return False

    print(output)

    if args.output_file:
        mode = "a" if state["written"] else "w"
        try:
            with open(args.output_file, mode, encoding="utf-8") as handle:
                handle.write(output)
                handle.write("\n")
        except OSError as exc:
            print(f"Error: cannot write output file '{args.output_file}': {exc}", file=sys.stderr)
            return False
        state["written"] = True
    return True


def run_data_check(network):
    """Print the data integrity report.

    Returns:
        0 if no issues were found, 1 otherwise.
    """
    print(
        f"Data summary: {len(network.station_to_number)} stations, "
        f"{network.graph.num_edges()} connections, {len(network.line_stations)} lines"
    )
    issues = network.check_integrity()
    if not issues:
        print("Data integrity check passed: no issues found.")
        return 0
    for issue in issues:
        print(issue)
    print(f"Data integrity check finished with {len(issues)} issue(s).")
    return 1


def _interactive(network, config, args):
    """Run the continuous query loop until the user quits."""
    print("Beijing Subway fare calculator. Enter 'Starting Station; Ending Station' "
          "('help' for help, 'quit' to exit).")
    state = {"written": False}
    while True:
        try:
            raw = input("Route> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        lowered = text.lower()
        if lowered in EXIT_WORDS:
            break
        if lowered in HELP_WORDS:
            print(HELP_TEXT)
            continue
        _answer(network, text, config, args, state)
    print("Goodbye.")
    return 0


def main(argv=None):
    """Program entry point.

    Returns:
        Process exit code.
    """
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        network = SubwayNetwork()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_data_check(network)

    preferred = parse_line_preference(args.line_preference)
    for line in preferred:
        if line not in network.line_stations:
            print(f"Warning: line '{line}' is not present in the network data", file=sys.stderr)

    config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                               preferred_lines=preferred)
    try:
        config.validate()
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if args.query is not None:
        state = {"written": False}
        return 0 if _answer(network, args.query, config, args, state) else 1
    return _interactive(network, config, args)
