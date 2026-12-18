"""Command-line interface: argument parsing and the continuous query loop."""
import argparse
import sys

from data_check import run_data_check
from data_loader import load_subway_data
from network import SubwayNetwork
from pathfinding import MODES, PathfindingConfig
from report import format_result
from route_service import QueryError, RouteService

EXIT_WORDS = ("q", "quit", "exit")


def _non_negative_int(value):
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError(f"invalid integer: {value!r}")
    if number < 0:
        raise argparse.ArgumentTypeError("must be a non-negative integer")
    return number


def build_arg_parser():
    """Create the argument parser for the CLI."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (interactive CLI).")
    parser.add_argument("--output_file", default=None,
                        help="write the most recent query result to this file")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=MODES, default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def _write_output_file(path, content):
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n")


def run_interactive(service, config, fmt, output_file=None,
                    input_func=input, output_func=print):
    """Continuously read queries until the user quits or input ends."""
    output_func("Enter a query as 'Starting Station; Ending Station' "
                "(type 'quit' to exit).")
    while True:
        try:
            text = input_func("> ")
        except (EOFError, KeyboardInterrupt):
            output_func("")
            break
        text = text.strip()
        if text.lower() in EXIT_WORDS:
            break
        if not text:
            continue

        try:
            start, end = service.parse_query(text)
            result = service.find_route(start, end, config)
            content = format_result(result, fmt)
        except QueryError as exc:
            output_func(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: never let one query crash the session
            output_func(f"Error: unexpected failure while processing the query: {exc}")
            continue

        output_func(content)
        if output_file:
            try:
                _write_output_file(output_file, content)
                output_func(f"Result written to {output_file}")
            except OSError as exc:
                output_func(f"Error: could not write output file: {exc}")


def main(argv=None):
    """CLI entry point. Returns a process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        network = SubwayNetwork(load_subway_data())
    except (OSError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return 0 if run_data_check(network) else 1

    preferred = []
    if args.line_preference:
        official = network.line_matches(args.line_preference)
        if official is None:
            print(f"Warning: line '{args.line_preference}' is not a known line; "
                  f"line preference ignored.")
        else:
            preferred = [official]

    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    service = RouteService(network)
    run_interactive(service, config, args.format, args.output_file)
    return 0
