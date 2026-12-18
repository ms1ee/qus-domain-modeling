"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import json
import sys

from data_check import check_integrity
from data_loader import DATA_FILE_PATH, load_subway_data
from network import SubwayNetwork
from pathfinding import PathfindingConfig
from query import QueryError, parse_query, query_route
from report import build_report, format_json, format_text

QUIT_COMMANDS = ("quit", "exit", "q")
PROMPT = "Enter query as 'Starting Station; Ending Station' (or 'quit' to exit): "


def build_arg_parser():
    """Create the argument parser for the program."""
    parser = argparse.ArgumentParser(
        prog="beijing_subway_fare",
        description="Beijing Subway fare calculation system (Dijkstra-based).")
    parser.add_argument("--output_file", default=None,
                        help="file to which query results are exported")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=PathfindingConfig.MODES,
                        default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser


def _run_data_check(network, out):
    errors, warnings = check_integrity(network)
    print("Data integrity check", file=out)
    print(f"  Stations: {len(network.number_to_station)}", file=out)
    print(f"  Connections: {network.graph.num_edges}", file=out)
    print(f"  Lines: {len(network.line_names)}", file=out)
    for msg in errors:
        print(f"  [ERROR] {msg}", file=out)
    for msg in warnings:
        print(f"  [WARNING] {msg}", file=out)
    if not errors and not warnings:
        print("  No problems found.", file=out)
    print(f"Result: {len(errors)} error(s), {len(warnings)} warning(s)", file=out)
    return 1 if errors else 0


def _append_text(path, text):
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(text + "\n\n")


def _write_json(path, reports):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(reports, fh, ensure_ascii=False, indent=2)


def main(argv=None, input_func=input, stdout=None, stderr=None):
    """Run the CLI.

    Returns:
        Process exit code (0 on success).
    """
    out = stdout if stdout is not None else sys.stdout
    err = stderr if stderr is not None else sys.stderr
    args = build_arg_parser().parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
        network = SubwayNetwork.from_data(data)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=err)
        return 1

    if args.check_data:
        return _run_data_check(network, out)

    if args.max_transfers is not None and args.max_transfers < 0:
        print("Error: --max_transfers must not be negative", file=err)
        return 2

    preferred = []
    if args.line_preference is not None:
        line = network.resolve_line(args.line_preference)
        if line is None:
            print(f"Error: line '{args.line_preference}' does not exist", file=err)
            return 2
        preferred.append(line)

    try:
        config = PathfindingConfig(args.mode, args.max_transfers, preferred)
    except ValueError as exc:
        print(f"Error: {exc}", file=err)
        return 2

    print("Beijing Subway fare calculator. Type 'quit' to exit.", file=out)
    collected_reports = []

    while True:
        try:
            raw = input_func(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print(file=out)
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in QUIT_COMMANDS:
            break

        try:
            start_text, end_text = parse_query(text)
            result = query_route(network, start_text, end_text, config)
        except QueryError as exc:
            print(f"Error: {exc}", file=out)
            continue
        except Exception as exc:  # last-resort guard to keep the session alive
            print(f"Error: unexpected failure while processing query: {exc}", file=out)
            continue

        if args.format == "json":
            rendered = format_json(result)
        else:
            rendered = format_text(result)
        print(rendered, file=out)
        print(file=out)

        if args.output_file:
            try:
                if args.format == "json":
                    collected_reports.append(build_report(result))
                    _write_json(args.output_file, collected_reports)
                else:
                    _append_text(args.output_file, rendered)
            except OSError as exc:
                print(f"Warning: could not write output file: {exc}", file=err)

    return 0
