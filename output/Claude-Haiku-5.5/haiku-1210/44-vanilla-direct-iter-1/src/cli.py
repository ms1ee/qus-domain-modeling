"""Command-line interface: argument parsing, interactive query loop and exit codes."""

import argparse
import sys

from data_loader import DataLoadError
from integrity_checker import check_data_integrity, format_integrity_report
from network import NetworkError, SubwayNetwork
from pathfinding import VALID_MODES, PathfindingConfig
from query_service import QueryError, parse_query_text, run_query
from report import format_json_report, format_text_report

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2

EXIT_COMMANDS = ("q", "quit", "exit")


def _non_negative_int(value):
    """argparse type for non-negative integers."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer: {value!r}") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value cannot be negative")
    return number


def build_arg_parser():
    """Create the argument parser for the program."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (shortest path + fare)."
    )
    parser.add_argument(
        "--output_file", default=None,
        help="write the latest query result to this file",
    )
    parser.add_argument(
        "--format", dest="fmt", choices=("text", "json"), default="text",
        help="output format: text (default) or json",
    )
    parser.add_argument(
        "--mode", choices=VALID_MODES, default="shortest_distance",
        help="path query mode (default: shortest_distance)",
    )
    parser.add_argument(
        "--max_transfers", type=_non_negative_int, default=None,
        help="maximum number of allowed transfers",
    )
    parser.add_argument(
        "--line_preference", default=None,
        help="preferred line name, e.g. 'Line 1'",
    )
    parser.add_argument(
        "--check_data", action="store_true",
        help="run the data integrity check and exit",
    )
    return parser


def build_config(args, network):
    """Create a PathfindingConfig from parsed arguments.

    Raises:
        ValueError: if the line preference is unknown or the config is invalid.
    """
    preferred = []
    if args.line_preference:
        preference = args.line_preference.strip()
        if preference not in network.all_lines():
            available = ", ".join(network.all_lines())
            raise ValueError(
                f"unknown line preference '{preference}'. Available lines: {available}"
            )
        preferred = [preference]
    return PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
    )


def render_result(result, fmt):
    """Render a query result in the requested format."""
    if fmt == "json":
        return format_json_report(result)
    return format_text_report(result)


def save_output(path, content):
    """Write rendered output to a file (UTF-8, overwriting previous content)."""
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content + "\n")


def run_interactive(network, config, output_file=None, fmt="text",
                    input_func=input, output_func=print):
    """Run the continuous query loop until the user quits.

    Returns:
        EXIT_OK when the loop ends normally.
    """
    output_func("Beijing Subway fare query system.")
    output_func("Enter a query as 'Starting Station; Ending Station' (type 'q' to quit).")
    while True:
        try:
            raw = input_func("> ")
        except (EOFError, KeyboardInterrupt):
            output_func("")
            break

        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break

        try:
            start_text, end_text = parse_query_text(text)
            result = run_query(network, start_text, end_text, config)
        except QueryError as exc:
            output_func(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: keep the session alive
            output_func(f"Error: unexpected failure while answering the query: {exc}")
            continue

        rendered = render_result(result, fmt)
        output_func(rendered)

        if output_file:
            try:
                save_output(output_file, rendered)
                output_func(f"Result written to {output_file}")
            except OSError as exc:
                output_func(f"Error: could not write output file: {exc}")
    return EXIT_OK


def main(argv=None):
    """Program entry point.

    Args:
        argv: optional list of command-line arguments (defaults to sys.argv).

    Returns:
        process exit code.
    """
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        network = SubwayNetwork()
    except (DataLoadError, NetworkError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return EXIT_ERROR

    if args.check_data:
        report = check_data_integrity(network)
        print(format_integrity_report(report))
        return EXIT_OK if report.passed else EXIT_ERROR

    try:
        config = build_config(args, network)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return EXIT_USAGE

    return run_interactive(network, config, args.output_file, args.fmt)
