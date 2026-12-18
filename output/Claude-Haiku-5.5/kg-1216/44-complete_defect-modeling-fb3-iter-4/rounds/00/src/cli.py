"""Command-line interface: argument parsing, input validation and continuous query loop."""

import argparse
import sys
from dataclasses import dataclass
from typing import Optional

from data_loader import DATA_FILE_PATH
from integrity import DataIntegrityChecker
from network import SubwayNetwork
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig
from report import PathReport, build_query_info, render_report
from route import RouteError, find_route

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_COMMANDS = ("quit", "exit", "q")


@dataclass
class CLIOptions:
    """Options collected from the command line."""

    output_file: Optional[str] = None
    format: str = "text"
    mode: str = MODE_SHORTEST_DISTANCE
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None
    check_data: bool = False


def build_arg_parser():
    """Create the argument parser for the program."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation system (interactive CLI).",
    )
    parser.add_argument("--output_file", default=None,
                        help="write the query result of each query to this file")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def parse_query(text):
    """Split 'Starting Station; Ending Station' into two stripped station names.

    Raises:
        ValueError: If the input does not follow the required format.
    """
    parts = text.split(";")
    if len(parts) != 2:
        raise ValueError(INPUT_FORMAT_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise ValueError(INPUT_FORMAT_MESSAGE)
    return start, end


def make_config(options):
    """Build the PathfindingConfig corresponding to the CLI options."""
    preferred = [options.line_preference] if options.line_preference else []
    return PathfindingConfig(mode=options.mode, max_transfers=options.max_transfers,
                             preferred_lines=preferred)


def answer_query(network, options, query_text, output=print):
    """Process one query line and print/export the result.

    Returns:
        bool: True if the query produced a route, False otherwise.
    """
    try:
        start, end = parse_query(query_text)
    except ValueError as exc:
        output(str(exc))
        return False

    config = make_config(options)
    try:
        route = find_route(network, start, end, config)
    except RouteError as exc:
        output(str(exc))
        return False
    except (ValueError, KeyError, IndexError) as exc:
        output("Path calculation failed: %s" % exc)
        return False

    query_info = build_query_info(route.start_station, route.end_station, config)
    try:
        content = render_report(route, query_info, options.format)
    except ValueError as exc:
        output(str(exc))
        return False
    output(content)

    if options.output_file:
        try:
            PathReport(options.format, content, options.output_file).save()
            output("Result written to %s" % options.output_file)
        except (OSError, ValueError) as exc:
            output("Could not write output file: %s" % exc)
            return False
    return True


def run_interactive(network, options, input_func=input, output=print):
    """Run the continuous query loop until the user quits or input ends.

    Returns:
        int: Process exit code (0 on normal termination).
    """
    output("Beijing Subway fare calculator. Enter 'Starting Station; Ending Station' "
           "(or 'quit' to exit).")
    while True:
        try:
            text = input_func("> ")
        except (EOFError, KeyboardInterrupt):
            output("")
            break
        stripped = text.strip()
        if not stripped:
            continue
        if stripped.lower() in EXIT_COMMANDS:
            break
        answer_query(network, options, stripped, output)
    return 0


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        network = SubwayNetwork.from_file(DATA_FILE_PATH)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print("Failed to load subway data: %s" % exc, file=sys.stderr)
        return 1

    if args.check_data:
        checker = DataIntegrityChecker()
        checker.check(network)
        print(checker.report())
        return 0 if checker.passed else 1

    options = CLIOptions(
        output_file=args.output_file,
        format=args.format,
        mode=args.mode,
        max_transfers=args.max_transfers,
        line_preference=args.line_preference,
        check_data=args.check_data,
    )

    if args.line_preference:
        canonical = network.resolve_line(args.line_preference)
        if canonical is None:
            print("Line '%s' does not exist, please check the line name" % args.line_preference,
                  file=sys.stderr)
            return 2
        options.line_preference = canonical

    return run_interactive(network, options)
