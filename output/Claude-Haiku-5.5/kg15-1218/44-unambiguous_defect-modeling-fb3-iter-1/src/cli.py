"""
Command-line interface for the Beijing Subway fare calculation system.

Interactive usage enters queries of the form "Starting Station; Ending Station"
(commas are also accepted as separators). Command-line options control the
output format, path mode, transfer limits, line preference, file export and
the data integrity check.
"""

import argparse
import json
import re
import sys

from data_loader import DATA_FILE_PATH, build_graph, load_subway_data, resolve_station_name
from integrity import DataIntegrityChecker
from pathfinding import MODES, PathfindingConfig, ShortestPath, SHORTEST_DISTANCE
from report import build_path_info, create_report, export_report


QUERY_SEPARATOR = re.compile(r"[;；,，]")
EXIT_WORDS = {"q", "quit", "exit"}
INPUT_FORMAT_ERROR = "Input format incorrect, please use 'Starting Station; Ending Station' format"


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI)."
    )
    parser.add_argument("--output_file", default=None,
                        help="write the latest query result to this file")
    parser.add_argument("--format", dest="format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(MODES), default=SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. 'Line 1' (comma-separated for several)")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser.parse_args(argv)


def parse_query_text(text):
    """Split user input into (starting_station_text, ending_station_text)."""
    parts = [p.strip() for p in QUERY_SEPARATOR.split(text)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise ValueError(INPUT_FORMAT_ERROR)
    return parts[0], parts[1]


def resolve_endpoints(graph, start_text, end_text):
    """Validate and standardize the start and end station names."""
    start = resolve_station_name(graph, start_text)
    if start is None:
        raise LookupError(
            f"Starting station '{start_text}' does not exist, please check the station name"
        )
    end = resolve_station_name(graph, end_text)
    if end is None:
        raise LookupError(
            f"Ending station '{end_text}' does not exist, please check the station name"
        )
    if start == end:
        raise ValueError("Starting station cannot be the same as the ending station")
    return start, end


def parse_line_preference(graph, text):
    """Validate the --line_preference value and return canonical line names."""
    if not text:
        return []
    known = graph.all_lines()
    result = []
    for raw in text.split(","):
        raw = raw.strip()
        if not raw:
            continue
        match = next((line for line in known if line.lower() == raw.lower()), None)
        if match is None:
            raise ValueError(f"Line '{raw}' does not exist")
        result.append(match)
    return result


def run_query(graph, start_name, end_name, args, preferred):
    """Compute the route for one query and return the path information dict."""
    config = PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
    )
    source = graph.station_to_number[start_name]
    target = graph.station_to_number[end_name]
    finder = ShortestPath(graph, source, config)
    vertices, edges = finder.path_with_edges(target)
    if not edges:
        raise RuntimeError(
            f"No path found from '{start_name}' to '{end_name}' under the current constraints"
        )
    query = {
        "start": start_name,
        "end": end_name,
        "mode": args.mode,
        "max_transfers": args.max_transfers,
        "line_preference": ", ".join(preferred) if preferred else None,
    }
    return build_path_info(graph, query, vertices, edges)


def handle_query(graph, text, args, preferred):
    """Process one raw query string and return the rendered report."""
    start_text, end_text = parse_query_text(text)
    start_name, end_name = resolve_endpoints(graph, start_text, end_text)
    info = run_query(graph, start_name, end_name, args, preferred)
    return create_report(info, args.format, args.output_file)


def _run_data_check(data, graph):
    checker = DataIntegrityChecker(data, graph)
    checker.check_all()
    print(checker.report_text())
    return 0 if checker.is_valid else 1


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    args = parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        print("Error: --max_transfers must not be negative", file=sys.stderr)
        return 2

    try:
        data = load_subway_data(DATA_FILE_PATH)
        graph = build_graph(data)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return _run_data_check(data, graph)

    try:
        preferred = parse_line_preference(graph, args.line_preference)
        PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                          preferred_lines=preferred)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    print("Beijing Subway fare calculation system")
    print("Enter a query as 'Starting Station; Ending Station' (or 'q' to quit).")

    while True:
        try:
            text = input("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = text.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break
        try:
            report = handle_query(graph, text, args, preferred)
        except (ValueError, LookupError) as exc:
            print(f"Error: {exc}")
            continue
        except RuntimeError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: keep the session alive
            print(f"Error: unexpected failure while calculating the path: {exc}")
            continue

        print(report.content)
        if args.output_file:
            try:
                export_report(report.content, args.output_file)
                print(f"Result exported to {args.output_file}")
            except OSError as exc:
                print(f"Error: cannot write output file: {exc}")

    return 0
