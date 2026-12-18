"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import datetime
import json
import re
import sys

from .data_loader import DataLoadError
from .data_manager import DataManager
from .pathfinding import MODE_COMPREHENSIVE, VALID_MODES, PathfindingConfig, ShortestPath
from .reporter import FORMAT_JSON, FORMAT_TEXT, QueryInfo, render_report
from .route import build_route, summarize

PROMPT = "Enter query 'Starting Station; Ending Station' (or 'quit' to exit): "
EXIT_COMMANDS = ("quit", "exit", "q")
SEPARATOR_PATTERN = re.compile(r"[;\uff1b,\uff0c]")  # ';', full-width ';', ',', full-width ','
FORMAT_ERROR_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class QueryError(Exception):
    """A user-facing error raised while handling a query."""


def parse_query(text):
    """Split 'Starting Station; Ending Station' into two raw station names."""
    parts = SEPARATOR_PATTERN.split(text)
    if len(parts) != 2:
        raise QueryError(FORMAT_ERROR_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise QueryError(FORMAT_ERROR_MESSAGE)
    return start, end


def resolve_station(network, label, raw):
    """Standardize a station name; raise QueryError if it does not exist."""
    found = network.find_station(raw)
    if found is None:
        raise QueryError(f"{label} station '{raw}' does not exist, please check the station name")
    return found


def parse_line_preference(network, text):
    """Parse a comma-separated list of line names into canonical names."""
    result = []
    for raw in text.split(","):
        raw = raw.strip()
        if not raw:
            continue
        found = network.find_line(raw)
        if found is None:
            raise ValueError(f"line '{raw}' does not exist, please check the line name")
        if found not in result:
            result.append(found)
    return result


def run_query(network, start_raw, end_raw, mode, max_transfers, preferred):
    """Validate input, compute the route and summarize it.

    Returns:
        (QueryInfo, Route, PathSummary)

    Raises:
        QueryError: for any user-facing failure.
    """
    start = resolve_station(network, "Starting", start_raw)
    end = resolve_station(network, "Ending", end_raw)
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")

    try:
        config = PathfindingConfig(mode=mode, max_transfers=max_transfers, preferred_lines=preferred)
        searcher = ShortestPath(network.graph, network.number_of(start), config)
        target = network.number_of(end)
        if not searcher.has_path(target):
            raise QueryError(
                f"No route found from '{start}' to '{end}' under the current constraints"
                + (f" (max transfers: {max_transfers})" if max_transfers is not None else "")
            )
        nodes, edges = searcher.path_with_edges(target)
        route = build_route(network, nodes, edges)
    except QueryError:
        raise
    except (ValueError, KeyError) as exc:
        raise QueryError(f"Path calculation failed: {exc}") from exc

    try:
        summary = summarize(route)
    except (ValueError, ArithmeticError) as exc:
        raise QueryError(f"Fare calculation failed: {exc}") from exc

    query = QueryInfo(
        start_station=start,
        end_station=end,
        mode=mode,
        timestamp=datetime.datetime.now().isoformat(timespec="seconds"),
    )
    return query, route, summary


def export_results(path, results, fmt):
    """Write all collected results to a file (JSON array or text blocks)."""
    if fmt == FORMAT_JSON:
        content = json.dumps(results, ensure_ascii=False, indent=2)
    else:
        content = "\n\n".join(results)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content + "\n")


def _non_negative_int(value):
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"expected an integer, got '{value}'") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value must not be negative")
    return number


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Beijing Subway fare calculation system (CLI).",
    )
    parser.add_argument("--output_file", default=None,
                        help="export all query results to this file")
    parser.add_argument("--format", choices=[FORMAT_TEXT, FORMAT_JSON], default=FORMAT_TEXT,
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_COMPREHENSIVE,
                        help="path query mode (default: comprehensive)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), e.g. 'Line 1' or 'Line 1,Line 2'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    manager = DataManager()
    try:
        network = manager.load()
    except DataLoadError as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        checker = manager.validate()
        print(checker.report())
        return 0 if checker.all_ok() else 1

    preferred = []
    if args.line_preference:
        try:
            preferred = parse_line_preference(network, args.line_preference)
        except ValueError as exc:
            parser.error(str(exc))

    print("Beijing Subway Fare Calculation System")
    print(f"Stations loaded: {network.station_count}. Type 'quit' to exit.")

    results = []
    while True:
        try:
            raw = input(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break
        try:
            start_raw, end_raw = parse_query(text)
            query, route, summary = run_query(
                network, start_raw, end_raw, args.mode, args.max_transfers, preferred)
            report = render_report(query, route, summary, args.format)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: never let one query crash the session
            print(f"Error: unexpected failure while processing query: {exc}")
            continue

        print(report.content)
        print()
        results.append(report.data if args.format == FORMAT_JSON else report.content)

        if args.output_file:
            try:
                export_results(args.output_file, results, args.format)
            except OSError as exc:
                print(f"Error: cannot write output file '{args.output_file}': {exc}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
