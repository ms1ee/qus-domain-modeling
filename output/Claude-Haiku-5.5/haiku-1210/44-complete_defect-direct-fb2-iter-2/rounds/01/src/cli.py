"""Command-line interface for the Beijing Subway fare calculation system.

Usage examples:
    python main.py
    python main.py --format json --output_file result.json
    python main.py --mode least_transfer --max_transfers 2 --line_preference "Line 1"
    python main.py --check_data
"""

import argparse
import sys

from data_loader import DATA_FILE_PATH, load_subway_data
from fare_calculator import Sum_money  # noqa: F401  (fare is computed inside path_report)
from path_report import build_route_report, format_json, format_text
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig, ShortestPath
from subway_network import SubwayNetwork

PROMPT = "Enter 'Starting Station; Ending Station' (or 'quit' to exit): "
QUIT_COMMANDS = {"q", "quit", "exit"}


class QueryInputError(ValueError):
    """Raised when a user query is malformed or refers to unknown stations."""


def _non_negative_int(text):
    """argparse type: a non-negative integer."""
    try:
        value = int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if value < 0:
        raise argparse.ArgumentTypeError("must be non-negative")
    return value


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(description="Beijing Subway fare calculation system")
    parser.add_argument(
        "--output_file", default=None,
        help="write each query result to this file (overwritten by each query)",
    )
    parser.add_argument(
        "--format", choices=["text", "json"], default="text",
        help="output format (default: text)",
    )
    parser.add_argument(
        "--mode", choices=list(VALID_MODES), default=MODE_SHORTEST_DISTANCE,
        help="path query mode (default: shortest_distance)",
    )
    parser.add_argument(
        "--max_transfers", type=_non_negative_int, default=None,
        help="maximum number of transfers allowed",
    )
    parser.add_argument(
        "--line_preference", default=None,
        help="preferred line(s), comma-separated, e.g. 'Line 1'",
    )
    parser.add_argument(
        "--check_data", action="store_true",
        help="run data integrity checks and exit",
    )
    return parser


def parse_query(text):
    """Split a 'Starting Station; Ending Station' input line.

    Returns:
        tuple: (start_text, end_text)

    Raises:
        QueryInputError: If the format is wrong.
    """
    message = "Input format incorrect, please use 'Starting Station; Ending Station' format"
    if ";" not in text:
        raise QueryInputError(message)
    parts = text.split(";")
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise QueryInputError(message)
    return parts[0].strip(), parts[1].strip()


def resolve_query(network, start_text, end_text):
    """Standardize station names and apply logical validation.

    Returns:
        tuple: (official_start_name, official_end_name)

    Raises:
        QueryInputError: If a station is unknown or start equals end.
    """
    start = network.resolve_station(start_text)
    if start is None:
        raise QueryInputError(
            f"Starting station '{start_text}' does not exist, please check the station name"
        )
    end = network.resolve_station(end_text)
    if end is None:
        raise QueryInputError(
            f"Ending station '{end_text}' does not exist, please check the station name"
        )
    if start == end:
        raise QueryInputError("Starting station cannot be the same as the ending station")
    return start, end


def resolve_preferred_lines(network, text):
    """Parse and validate a comma-separated list of preferred lines."""
    if not text:
        return []
    result = []
    for item in text.split(","):
        item = item.strip()
        if not item:
            continue
        line = network.resolve_line(item)
        if line is None:
            raise ValueError(f"line preference '{item}' does not exist")
        if line not in result:
            result.append(line)
    return result


def compute_route(network, start, end, config):
    """Run the shortest-path search.

    Returns:
        tuple: (nodes, edges, transfer_count); nodes is empty if no route exists.
    """
    source = network.get_number(start)
    target = network.get_number(end)
    finder = ShortestPath(network.graph, source, config)
    nodes, edges = finder.path_with_edges(target)
    if not nodes:
        return [], [], 0
    return nodes, edges, finder.get_transfer_count(target)


def emit(report, output_format, output_file):
    """Print a report, or write it to a file when output_file is given."""
    text = format_json(report) if output_format == "json" else format_text(report)
    if output_file:
        with open(output_file, "w", encoding="utf-8") as handle:
            handle.write(text + "\n")
        print(f"Result saved to {output_file}")
    else:
        print(text)


def interactive_loop(network, config, output_format, output_file):
    """Repeatedly read and answer queries until the user quits."""
    print("Beijing Subway fare calculator. Type 'quit' to exit.")
    while True:
        try:
            raw = input(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break

        text = raw.strip()
        if not text:
            continue
        if text.lower() in QUIT_COMMANDS:
            break

        try:
            start_text, end_text = parse_query(text)
            start, end = resolve_query(network, start_text, end_text)
        except QueryInputError as exc:
            print(f"Error: {exc}")
            continue

        try:
            nodes, edges, transfers = compute_route(network, start, end, config)
        except (KeyError, ValueError, IndexError) as exc:
            print(f"Error: path calculation failed: {exc}")
            continue
        if not nodes:
            print(f"No route found from '{start}' to '{end}' under the current settings.")
            continue

        try:
            report = build_route_report(network, start, end, config.mode, nodes, edges, transfers)
        except (ValueError, OverflowError, KeyError) as exc:
            print(f"Error: fare calculation failed: {exc}")
            continue

        try:
            emit(report, output_format, output_file)
        except OSError as exc:
            print(f"Error: could not write output: {exc}")


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
        network = SubwayNetwork(data)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        issues = network.check_data()
        if issues:
            for issue in issues:
                print(f"- {issue}")
            print(f"Data check found {len(issues)} issue(s).")
            return 1
        print("Data check passed: no issues found.")
        return 0

    try:
        preferred = resolve_preferred_lines(network, args.line_preference)
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    interactive_loop(network, config, args.format, args.output_file)
    return 0
