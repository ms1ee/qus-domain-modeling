"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse

from data_loader import DATA_FILE_PATH, load_subway_data
from errors import SubwayError
from network import SubwayNetwork
from pathfinding import VALID_MODES, PathfindingConfig
from query import parse_query_input, run_query
from report import format_json, format_text

EXIT_OK = 0
EXIT_FAILURE = 1
EXIT_USAGE = 2

PROMPT = "Enter query as 'Starting Station; Ending Station' (or 'quit' to exit): "
QUIT_WORDS = ("quit", "exit", "q")


def build_arg_parser():
    """Create the argument parser for the program."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway shortest path and fare calculator.")
    parser.add_argument("--output_file", default=None,
                        help="write the latest query result to this file")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line, e.g. 'Line 1' (comma-separated for several)")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def parse_line_preference(text):
    """Split a comma-separated line preference string into a list of names."""
    if not text:
        return []
    return [part.strip() for part in text.split(",") if part.strip()]


def render_result(summary, fmt):
    """Render a query result in the requested format."""
    if fmt == "json":
        return format_json(summary)
    return format_text(summary)


def write_output_file(path, content):
    """Write content to path (UTF-8), replacing any previous content."""
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n")


def run_integrity_check(network, output_fn=print):
    """Run the data integrity check and print the report.

    Returns:
        int: EXIT_OK if the data passes, EXIT_FAILURE otherwise.
    """
    report = network.check_integrity()
    output_fn(report.to_text())
    return EXIT_OK if report.is_ok else EXIT_FAILURE


def run_interactive(network, config, fmt="text", output_file=None,
                    input_fn=input, output_fn=print):
    """Run the continuous query loop until the user quits.

    Each query is validated, computed and displayed. Errors are reported
    without terminating the loop so that the user can continue querying.

    Returns:
        int: EXIT_OK when the loop ends normally.
    """
    output_fn("Beijing Subway Fare Calculator (type 'quit' to exit)")
    while True:
        try:
            text = input_fn(PROMPT)
        except (EOFError, KeyboardInterrupt):
            output_fn("")
            break

        stripped = text.strip()
        if not stripped:
            continue
        if stripped.lower() in QUIT_WORDS:
            break

        try:
            start, end = parse_query_input(stripped)
            summary = run_query(network, start, end, config)
        except SubwayError as exc:
            output_fn(f"Error: {exc}")
            continue
        except Exception as exc:  # keep the session alive on unexpected failures
            output_fn(f"Unexpected error while processing the query: {exc}")
            continue

        output_fn(render_result(summary, fmt))

        if output_file:
            try:
                write_output_file(output_file, render_result(summary, fmt))
                output_fn(f"Result written to {output_file}")
            except OSError as exc:
                output_fn(f"Error: could not write output file '{output_file}': {exc}")
        output_fn("")
    return EXIT_OK


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        print("Error: --max_transfers must not be negative")
        return EXIT_USAGE

    try:
        data = load_subway_data(DATA_FILE_PATH)
        network = SubwayNetwork(data)
    except SubwayError as exc:
        print(f"Error: failed to load subway data: {exc}")
        return EXIT_FAILURE

    if args.check_data:
        return run_integrity_check(network)

    preferred = parse_line_preference(args.line_preference)
    known_lines = set(network.line_names())
    for line in preferred:
        if line not in known_lines:
            print(f"Warning: line preference '{line}' is not a known line")

    try:
        config = PathfindingConfig(mode=args.mode,
                                   max_transfers=args.max_transfers,
                                   preferred_lines=preferred)
    except SubwayError as exc:
        print(f"Error: {exc}")
        return EXIT_USAGE

    return run_interactive(network, config, fmt=args.format, output_file=args.output_file)
