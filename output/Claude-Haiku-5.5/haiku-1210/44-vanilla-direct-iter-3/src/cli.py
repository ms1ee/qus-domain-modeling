"""Command-line interface for the Beijing Subway fare calculation system."""
import argparse
import json
import sys

from data_check import check_data, format_check_report
from data_loader import DATA_FILE_PATH, load_subway_data
from network import NetworkError, SubwayNetwork
from pathfinding import (MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig)
from report import FORMAT_JSON, FORMAT_TEXT, export_results, render_json, render_text
from route_service import RouteQueryError, query_route

INPUT_PROMPT = "Enter 'Starting Station; Ending Station' (or 'q' to quit): "
EXIT_COMMANDS = ("q", "quit", "exit")


class QueryFormatError(Exception):
    """Raised when the user input does not follow the query format."""


def parse_query(text):
    """Split 'Starting Station; Ending Station' into two stripped names."""
    normalized = text.replace("\uff1b", ";")  # accept full-width semicolon too
    parts = normalized.split(";")
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise QueryFormatError(
            "Input format incorrect, please use 'Starting Station; Ending Station' format")
    return parts[0].strip(), parts[1].strip()


def parse_line_preference(text):
    """Parse a comma-separated list of preferred lines (None -> empty list)."""
    if not text:
        return []
    return [item.strip() for item in text.split(",") if item.strip()]


def build_arg_parser():
    """Create the argument parser for the CLI."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare and route calculator (Dijkstra-based).")
    parser.add_argument("--output_file", default=None,
                        help="export query results to this file")
    parser.add_argument("--format", dest="output_format", choices=(FORMAT_TEXT, FORMAT_JSON),
                        default=FORMAT_TEXT, help="output format (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), e.g. \"Line 1\" (comma-separated for several)")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def run_session(network, config, output_format, output_file):
    """Run the interactive query loop until the user quits."""
    results = []
    print("Beijing Subway Fare Calculator (mode: %s)" % config.mode)
    print("Type 'q' to quit.")
    while True:
        try:
            raw = input(INPUT_PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break

        try:
            start_text, end_text = parse_query(text)
        except QueryFormatError as exc:
            print("Error: %s" % exc)
            continue

        start = network.find_station(start_text)
        if start is None:
            print("Error: Starting station '%s' does not exist, please check the station name"
                  % start_text)
            continue
        end = network.find_station(end_text)
        if end is None:
            print("Error: Ending station '%s' does not exist, please check the station name"
                  % end_text)
            continue
        if start != start_text:
            print("Using standard starting station name: %s" % start)
        if end != end_text:
            print("Using standard ending station name: %s" % end)
        if start == end:
            print("Error: Starting station cannot be the same as the ending station")
            continue

        try:
            result = query_route(network, start, end, config)
        except RouteQueryError as exc:
            print("Error: %s" % exc)
            continue
        except Exception as exc:  # defensive: never crash the interactive loop
            print("Error: unexpected failure while calculating the route: %s" % exc)
            continue

        if output_format == FORMAT_JSON:
            print(render_json(result))
        else:
            print(render_text(result))
        results.append(result)

        if output_file:
            try:
                export_results(results, output_format, output_file)
                print("Results saved to %s" % output_file)
            except (OSError, ValueError) as exc:
                print("Error: unable to write output file: %s" % exc)
    print("Goodbye.")


def main(argv=None):
    """CLI entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print("Error: unable to load subway data: %s" % exc, file=sys.stderr)
        return 1

    if args.check_data:
        report = check_data(data)
        print(format_check_report(report))
        return 0 if report.is_ok else 1

    try:
        network = SubwayNetwork.from_data(data)
    except (NetworkError, KeyError, TypeError, ValueError) as exc:
        print("Error: unable to build subway network: %s" % exc, file=sys.stderr)
        return 1

    try:
        config = PathfindingConfig(mode=args.mode,
                                   max_transfers=args.max_transfers,
                                   preferred_lines=parse_line_preference(args.line_preference))
    except ValueError as exc:
        print("Error: invalid option: %s" % exc, file=sys.stderr)
        return 2

    known_lines = set(network.all_lines())
    for line in config.preferred_lines:
        if line not in known_lines:
            print("Warning: line '%s' is not in the network data" % line)

    run_session(network, config, args.output_format, args.output_file)
    return 0


if __name__ == "__main__":
    sys.exit(main())
