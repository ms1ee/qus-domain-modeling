"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import sys

from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from data_management import run_integrity_check
from models import build_network
from pathfinding import PathfindingConfig, VALID_MODES
from query import QueryError, run_query
from report import export_result, render_json, render_text


FORMAT_CHOICES = ("text", "json")
QUIT_COMMANDS = ("q", "quit", "exit")
PROMPT = "Enter route as 'Starting Station; Ending Station' (or 'quit' to exit): "


def build_arg_parser():
    """Create the argument parser for the CLI."""
    parser = argparse.ArgumentParser(
        prog="beijing-subway-fare",
        description="Beijing Subway shortest path and fare calculator.",
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=FORMAT_CHOICES, default="text",
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), comma separated, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def parse_line_preference(value):
    """Turn '--line_preference' text into a list of line names."""
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def run_interactive(network, config, fmt, output_file,
                    input_func=input, output_func=print):
    """Run the continuous query loop until the user quits.

    Returns:
        Process exit code (0).
    """
    output_func("Beijing Subway fare calculator. Type 'quit' to exit.")
    while True:
        try:
            raw = input_func(PROMPT)
        except (EOFError, KeyboardInterrupt):
            output_func("")
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in QUIT_COMMANDS:
            break
        try:
            summary = run_query(network, text, config)
        except QueryError as exc:
            output_func(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: keep the loop alive
            output_func(f"Unexpected error while processing the query: {exc}")
            continue

        output_func(render_text(summary) if fmt == "text" else render_json(summary))

        if output_file:
            try:
                export_result(summary, output_file, fmt)
                output_func(f"Result saved to {output_file}")
            except OSError as exc:
                output_func(f"Error: could not write output file: {exc}")
    output_func("Goodbye.")
    return 0


def main(argv=None):
    """CLI entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except DataLoadError as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = run_integrity_check(data)
        print(report.format())
        return 0 if report.is_ok else 1

    try:
        network = build_network(data)
    except (KeyError, TypeError, ValueError) as exc:
        print(f"Error: subway data is malformed: {exc}", file=sys.stderr)
        return 1

    preferred = parse_line_preference(args.line_preference)
    known_lines = set(network.line_names())
    for line in preferred:
        if line not in known_lines:
            print(f"Warning: line '{line}' is not a known line; the preference has no effect",
                  file=sys.stderr)

    try:
        config = PathfindingConfig(mode=args.mode,
                                   max_transfers=args.max_transfers,
                                   preferred_lines=preferred)
    except ValueError as exc:
        parser.error(str(exc))

    return run_interactive(network, config, args.format, args.output_file)
