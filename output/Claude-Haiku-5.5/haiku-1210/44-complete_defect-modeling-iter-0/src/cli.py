"""Command-line interface: argument parsing, continuous query loop and output."""

import argparse
import json
import sys

from data_checker import run_data_check
from data_loader import DATA_FILE_PATH, load_subway_data
from models import Query
from network_builder import build_graph
from pathfinding import VALID_MODES, PathfindingConfig
from report import format_json, format_text, write_report
from route_planner import NoRouteError, plan_route, summarize_route
from validation import (
    InputFormatError,
    LogicalValidationError,
    StationNotFoundError,
    validate_query,
)

EXIT_WORDS = ("q", "quit", "exit")
PROMPT = "Enter query ('Starting Station; Ending Station', 'q' to quit): "


def build_arg_parser():
    """Create the argument parser for the program."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI)."
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="Export query results to this file (text: appended; json: one JSON object per line).",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format for query results (default: text).",
    )
    parser.add_argument(
        "--mode",
        choices=VALID_MODES,
        default="shortest_distance",
        help="Path query mode (default: shortest_distance).",
    )
    parser.add_argument(
        "--max_transfers",
        type=int,
        default=None,
        help="Maximum number of transfers allowed.",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help="Preferred line name, e.g. 'Line 1'.",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="Run the data integrity check and exit.",
    )
    return parser


def build_config(args, graph):
    """Create a ``PathfindingConfig`` from parsed arguments.

    Prints a warning if the preferred line is not present in the network.
    """
    config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers)
    if args.line_preference:
        preferred = args.line_preference.strip()
        config.preferred_lines = [preferred]
        if preferred not in graph.all_lines():
            print(f"Warning: line '{preferred}' is not part of the network; preference ignored.")
    return config


def handle_query(graph, text, config):
    """Validate, route and format a single query.

    Args:
        graph: The ``Graph`` of the network.
        text: Raw user input.
        config: ``PathfindingConfig`` to use.

    Returns:
        tuple: ``(query, route, summary)`` on success, or None after printing
        an error message.
    """
    try:
        start, end = validate_query(graph, text)
    except (InputFormatError, StationNotFoundError, LogicalValidationError) as exc:
        print(f"Error: {exc}")
        return None

    try:
        route = plan_route(graph, start, end, config)
    except NoRouteError as exc:
        print(f"Error: {exc}")
        return None
    except (KeyError, ValueError) as exc:
        print(f"Path calculation error: {exc}")
        return None

    query = Query(
        start_station=start,
        end_station=end,
        mode=config.mode,
        max_transfers=config.max_transfers,
        line_preference=config.preferred_lines[0] if config.preferred_lines else None,
    )
    try:
        summary = summarize_route(route)
    except (TypeError, ValueError) as exc:
        print(f"Fare calculation error: {exc}")
        return None
    return query, route, summary


def run_interactive(graph, args, config, input_func=input, output=print):
    """Run the continuous query loop until the user quits.

    Args:
        graph: The ``Graph`` of the network.
        args: Parsed command-line arguments.
        config: ``PathfindingConfig`` to use for every query.
        input_func: Function used to read user input (injectable for testing).
        output: Function used to print messages.

    Returns:
        int: Exit status (0 on normal termination).
    """
    output("Beijing Subway Fare Calculator")
    output("Enter 'Starting Station; Ending Station' to query, or 'q' to quit.")
    file_started = False

    while True:
        try:
            raw = input_func(PROMPT)
        except (EOFError, KeyboardInterrupt):
            output("")
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break

        result = handle_query(graph, text, config)
        if result is None:
            continue
        query, route, summary = result

        if args.format == "json":
            console_text = format_json(query, route, summary, indent=2)
            file_text = format_json(query, route, summary, indent=None) + "\n"
        else:
            console_text = format_text(query, route, summary)
            file_text = console_text + "\n\n"
        output(console_text)

        if args.output_file:
            try:
                write_report(file_text, args.output_file, append=file_started)
                file_started = True
            except OSError as exc:
                output(f"Error: could not write output file: {exc}")
    return 0


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        int: Process exit status.
    """
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be non-negative")

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except (OSError, ValueError) as exc:
        print(f"Error: could not load subway data: {exc}")
        return 1

    if args.check_data:
        result = run_data_check(data)
        print(result.message)
        return 0 if result.passed else 1

    try:
        graph = build_graph(data)
    except (ValueError, KeyError, TypeError) as exc:
        print(f"Error: could not build the subway network: {exc}")
        return 1

    config = build_config(args, graph)
    return run_interactive(graph, args, config)


if __name__ == "__main__":
    sys.exit(main())
