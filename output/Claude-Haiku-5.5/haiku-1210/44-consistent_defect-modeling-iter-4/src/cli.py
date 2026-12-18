"""Command-line interface for the Beijing Subway fare calculator."""

import argparse
import os
import sys

try:
    from .data_loader import DataLoadError, load_subway_data
    from .integrity import DataIntegrityChecker
    from .models import Query
    from .network import StationNotFoundError, build_graph, plan_route, resolve_station
    from .pathfinding import VALID_MODES, PathfindingConfig, PathNotFoundError
    from .report import SUPPORTED_FORMATS, build_path_report
except ImportError:  # executed when src/ is on sys.path directly
    from data_loader import DataLoadError, load_subway_data
    from integrity import DataIntegrityChecker
    from models import Query
    from network import StationNotFoundError, build_graph, plan_route, resolve_station
    from pathfinding import VALID_MODES, PathfindingConfig, PathNotFoundError
    from report import SUPPORTED_FORMATS, build_path_report

FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
# Accepted separators (semicolon preferred, comma also accepted; full-width forms too).
SEPARATORS = (";", "\uff1b", ",", "\uff0c")
EXIT_COMMANDS = ("q", "quit", "exit")


class QueryFormatError(ValueError):
    """The user's query text does not follow the 'Start; End' format."""


class QueryLogicError(ValueError):
    """The query is syntactically valid but logically invalid."""


class QueryResult:
    """Outcome of a successful query: route, query info, report and notes."""

    def __init__(self, route, query, report, notes):
        self.route = route
        self.query = query
        self.report = report
        self.notes = notes


def parse_query_text(text):
    """Split 'Starting Station; Ending Station' into two stripped names."""
    stripped = text.strip()
    for separator in SEPARATORS:
        if separator in stripped:
            parts = stripped.split(separator)
            break
    else:
        raise QueryFormatError(FORMAT_MESSAGE)
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise QueryFormatError(FORMAT_MESSAGE)
    return parts[0].strip(), parts[1].strip()


def _non_negative_int(value):
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError(f"invalid integer value: '{value}'")
    if number < 0:
        raise argparse.ArgumentTypeError("value must be a non-negative integer")
    return number


def build_arg_parser():
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation system (CLI).")
    parser.add_argument("--output_file", default=None,
                        help="write the latest query result to this file")
    parser.add_argument("--format", dest="format", choices=SUPPORTED_FORMATS, default="text",
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def process_query(graph, text, args):
    """Validate and execute one query. Returns a QueryResult or raises."""
    start_raw, end_raw = parse_query_text(text)
    start, start_exact = resolve_station(graph, start_raw, "Starting")
    end, end_exact = resolve_station(graph, end_raw, "Ending")

    notes = []
    if not start_exact:
        notes.append(f"Note: '{start_raw}' was matched to the nearest station '{start}'.")
    if not end_exact:
        notes.append(f"Note: '{end_raw}' was matched to the nearest station '{end}'.")
    if start == end:
        raise QueryLogicError("Starting station cannot be the same as the ending station")

    preferred = [args.line_preference] if args.line_preference else []
    config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                               preferred_lines=preferred)
    route = plan_route(graph, start, end, config)
    query = Query(start_station=start, end_station=end, mode=args.mode,
                  max_transfers=args.max_transfers, line_preference=args.line_preference)
    report = build_path_report(route, query, args.format)
    return QueryResult(route, query, report, notes)


def write_output_file(path, content):
    """Write the report content to ``path`` (UTF-8), creating directories if needed."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content + "\n")


def run_data_check():
    """Execute the data integrity check and return a process exit code."""
    try:
        data = load_subway_data()
    except DataLoadError as exc:
        print(f"Error: {exc}")
        return 1
    checker = DataIntegrityChecker(data)
    passed = checker.run()
    print(checker.summary())
    return 0 if passed else 1


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.check_data:
        return run_data_check()

    try:
        data = load_subway_data()
        graph = build_graph(data)
    except (DataLoadError, ValueError, KeyError, TypeError) as exc:
        print(f"Error: failed to load the subway network: {exc}", file=sys.stderr)
        return 1

    if args.line_preference and args.line_preference not in graph.all_lines():
        print(f"Warning: line '{args.line_preference}' is not a known subway line.")

    print("Beijing Subway Fare Calculator")
    print(f"Mode: {args.mode} | Format: {args.format} | "
          f"Max transfers: {args.max_transfers if args.max_transfers is not None else 'unlimited'}")
    print("Enter queries as 'Starting Station; Ending Station' ('q' to quit).")

    while True:
        try:
            raw = input("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break

        try:
            result = process_query(graph, text, args)
        except (QueryFormatError, StationNotFoundError, QueryLogicError, PathNotFoundError) as exc:
            print(f"Error: {exc}")
            continue
        except (ValueError, TypeError, ArithmeticError) as exc:
            print(f"Error: fare or distance calculation failed: {exc}")
            continue
        except Exception as exc:  # keep the interactive loop alive on unexpected faults
            print(f"Error: unexpected failure while processing the query: {exc}")
            continue

        for note in result.notes:
            print(note)
        print(result.report.content)

        if args.output_file:
            try:
                write_output_file(args.output_file, result.report.content)
                print(f"Result written to {args.output_file}")
            except OSError as exc:
                print(f"Error: could not write output file: {exc}")

    return 0
