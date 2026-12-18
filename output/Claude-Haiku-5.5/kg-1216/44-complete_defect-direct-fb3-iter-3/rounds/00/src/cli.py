"""Command-line interface: argument parsing, input validation and the query loop."""

import argparse
import sys

from data_check import run_integrity_check
from data_loader import load_subway_data
from path_report import build_path_summary, format_json, format_text
from pathfinding import (MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig,
                         ShortestPath)
from subway_network import SubwayNetwork

EXIT_COMMANDS = ("quit", "exit", "q")
QUERY_PROMPT = "Enter query ('Starting Station; Ending Station', or 'quit' to exit): "
SEPARATOR = "-" * 60


class QueryError(Exception):
    """A user-facing error raised while handling a single query."""


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (command line)")
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def parse_query(text):
    """Split a 'Starting Station; Ending Station' query into two names."""
    parts = text.split(";")
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise QueryError("Input format incorrect, please use 'Starting Station; Ending Station' format")
    return parts[0].strip(), parts[1].strip()


def resolve_station(network, raw, role):
    """Map user input to an official station name or raise QueryError."""
    name = network.standardize_station(raw)
    if name is None:
        raise QueryError(f"{role} station '{raw.strip()}' does not exist, please check the station name")
    return name


def answer_query(network, config, start_raw, end_raw) -> dict:
    """Validate the query, compute the optimal route and build its summary.

    Raises:
        QueryError: For invalid input, unknown stations, unreachable routes or
            path/fare calculation failures.
    """
    start = resolve_station(network, start_raw, "Starting")
    end = resolve_station(network, end_raw, "Ending")
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")

    try:
        search = ShortestPath(network.graph, network.get_number(start), config)
    except (ValueError, KeyError) as exc:
        raise QueryError(f"Path calculation failed: {exc}") from exc

    target = network.get_number(end)
    if not search.has_path_to(target):
        raise QueryError(f"No route found from '{start}' to '{end}' under the current settings")

    nodes, edges = search.path_with_edges(target)
    try:
        return build_path_summary(network, start, end, nodes, edges, config.mode)
    except (ValueError, TypeError) as exc:
        raise QueryError(f"Fare calculation failed: {exc}") from exc


def _append_to_file(path, summary, output_format):
    """Append one query result to the output file."""
    with open(path, "a", encoding="utf-8") as fh:
        if output_format == "json":
            fh.write(format_json(summary, indent=None) + "\n")
        else:
            fh.write(format_text(summary) + "\n" + SEPARATOR + "\n")


def run_cli(argv=None) -> int:
    """Run the interactive CLI and return the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        network = SubwayNetwork(load_subway_data())
    except (OSError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = run_integrity_check(network)
        print(report.to_text())
        return 0 if report.passed else 1

    if args.max_transfers is not None and args.max_transfers < 0:
        print("Error: --max_transfers must be a non-negative integer", file=sys.stderr)
        return 2

    preferred = []
    if args.line_preference:
        line = network.find_line(args.line_preference)
        if line is None:
            print(f"Error: line preference '{args.line_preference}' does not exist. "
                  f"Available lines: {', '.join(network.line_names())}", file=sys.stderr)
            return 2
        preferred.append(line)

    config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                               preferred_lines=preferred)

    print("Beijing Subway fare calculator. Type 'quit' to exit.")
    while True:
        try:
            raw = input(QUERY_PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break

        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break

        try:
            start, end = parse_query(text)
            summary = answer_query(network, config, start, end)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue

        if args.format == "json":
            print(format_json(summary))
        else:
            print(format_text(summary))
        print()

        if args.output_file:
            try:
                _append_to_file(args.output_file, summary, args.format)
            except OSError as exc:
                print(f"Error: could not write output file: {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(run_cli())
