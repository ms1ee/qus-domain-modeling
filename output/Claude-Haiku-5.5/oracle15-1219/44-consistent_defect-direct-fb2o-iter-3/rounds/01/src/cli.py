"""
Command-line interface for the Beijing Subway fare calculation system.

Supports one-shot configuration through command-line arguments and an
interactive loop that keeps answering queries until the user quits.
"""

import argparse
import sys

from data_loader import DataLoadError, load_subway_data
from path_visualizer import render_json, render_text
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig
from query_service import (
    InputFormatError,
    QueryError,
    parse_query_input,
    run_query,
)
from subway_network import StationNotFoundError, SubwayNetwork

PROMPT = "Enter 'Starting Station; Ending Station' (or 'q' to quit): "
EXIT_WORDS = {"q", "quit", "exit"}
RECORD_SEPARATOR = "-" * 60


def _non_negative_int(text):
    try:
        value = int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if value < 0:
        raise argparse.ArgumentTypeError("must be non-negative")
    return value


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI)"
    )
    parser.add_argument("--output_file", default=None,
                        help="Append query results to this file")
    parser.add_argument("--format", dest="output_format", choices=["text", "json"],
                        default="text", help="Output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_SHORTEST_DISTANCE,
                        help="Path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="Maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line(s), e.g. 'Line 1' (comma-separated for several)")
    parser.add_argument("--check_data", action="store_true",
                        help="Run data integrity check and exit")
    return parser


def build_config(args):
    """Build a PathfindingConfig from parsed arguments."""
    preferred = []
    if args.line_preference:
        preferred = [item.strip() for item in args.line_preference.split(",") if item.strip()]
    return PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
    )


def run_check(network, out=print):
    """Run integrity checks, print the report and return an exit code."""
    errors, warnings = network.check_integrity()
    out("Data integrity check")
    out(f"  Stations : {network.graph.num_vertices}")
    out(f"  Edges    : {network.graph.num_edges}")
    out(f"  Lines    : {len(network.lines)}")
    if not errors and not warnings:
        out("  Result   : OK, no issues found")
    for message in errors:
        out(f"  [ERROR]   {message}")
    for message in warnings:
        out(f"  [WARNING] {message}")
    if errors:
        out(f"  Result   : FAILED with {len(errors)} error(s)")
        return 1
    out(f"  Result   : PASSED with {len(warnings)} warning(s)")
    return 0


def _emit(text, output_file, out):
    """Print text and optionally append it to the output file."""
    out(text)
    if output_file:
        try:
            with open(output_file, "a", encoding="utf-8") as handle:
                handle.write(text + "\n" + RECORD_SEPARATOR + "\n")
        except OSError as exc:
            out(f"Warning: could not write to '{output_file}': {exc}")


def _format_result(result, output_format):
    if output_format == "json":
        return render_json(result)
    return render_text(result)


def run_interactive(network, config, output_format="text", output_file=None,
                    input_func=input, out=print):
    """
    Run the continuous query loop.

    Returns:
        int: Process exit code (0 on normal exit).
    """
    while True:
        try:
            raw = input_func(PROMPT)
        except (EOFError, KeyboardInterrupt):
            out("")
            return 0

        text = raw.strip()
        if text.lower() in EXIT_WORDS:
            return 0
        if not text:
            continue

        try:
            start_text, end_text = parse_query_input(text)
            result = run_query(network, start_text, end_text, config)
            _emit(_format_result(result, output_format), output_file, out)
        except InputFormatError as exc:
            out(f"Error: {exc}")
        except StationNotFoundError as exc:
            out(f"Error: {exc}")
        except QueryError as exc:
            out(f"Error: {exc}")
        except Exception as exc:  # pylint: disable=broad-except
            out(f"Unexpected error while processing the query: {exc}")


def main(argv=None):
    """Entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        data = load_subway_data()
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    try:
        network = SubwayNetwork(data)
    except (ValueError, KeyError) as exc:
        print(f"Error: failed to build subway network: {exc}", file=sys.stderr)
        return 2

    if args.check_data:
        return run_check(network)

    try:
        config = build_config(args)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if config.preferred_lines:
        unknown = [line for line in config.preferred_lines if line not in network.lines]
        for line in unknown:
            print(f"Warning: preferred line '{line}' is not in the dataset")

    print("Beijing Subway Fare Calculator. Type 'q' to quit.")
    return run_interactive(network, config, args.output_format, args.output_file)
