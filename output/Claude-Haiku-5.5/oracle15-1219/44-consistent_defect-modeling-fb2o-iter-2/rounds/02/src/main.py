"""Command-line interface of the Beijing Subway fare calculation system.

Usage examples:
    python main.py
    python main.py --mode comprehensive --format json
    python main.py --mode least_transfer --max_transfers 2 --line_preference "Line 1"
    python main.py --output_file result.txt
    python main.py --check_data
"""

import argparse
import json
import re
import sys

from data_loader import DataLoadError
from data_manager import DataManager, StationNotFoundError, normalize_name
from path_report import build_report_dict, build_route, make_summary, render_text
from pathfinding import MODES, PathfindingConfig, ShortestPath

EXIT_COMMANDS = ("q", "quit", "exit")
SEPARATOR_PATTERN = re.compile(r"[;；,，]")
FORMAT_HELP = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class QueryError(Exception):
    """A user-facing error raised while handling a query."""


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Beijing Subway fare calculation system")
    parser.add_argument("--output_file", default=None,
                        help="File to which query results are exported")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="Output format (default: text)")
    parser.add_argument("--mode", choices=list(MODES), default="shortest_distance",
                        help="Path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line name, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="Run the data integrity check and exit")
    args = parser.parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must not be negative")
    return args


def parse_query(text):
    """Split a 'Starting Station; Ending Station' input into two names.

    Raises:
        QueryError: If the input does not contain exactly two non-empty parts.
    """
    parts = [part.strip() for part in SEPARATOR_PATTERN.split(text.strip())]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise QueryError(FORMAT_HELP)
    return parts[0], parts[1]


def parse_line_preference(value):
    """Convert the --line_preference value into a list of line names."""
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def resolve_station_name(data_manager, raw, role):
    """Resolve a user-entered station name, raising a QueryError if unknown."""
    try:
        return data_manager.resolve_station(raw)
    except StationNotFoundError as exc:
        raise QueryError(
            f"{role} station '{raw}' does not exist, please check the station name"
        ) from exc


def run_query(data_manager, text, args, preferred_lines):
    """Execute one query and return its results.

    Returns:
        tuple: (start name, end name, Route, PathSummary, list of notes).

    Raises:
        QueryError: On any user-facing validation or calculation error.
    """
    start_raw, end_raw = parse_query(text)
    start = resolve_station_name(data_manager, start_raw, "Starting")
    end = resolve_station_name(data_manager, end_raw, "Ending")

    notes = []
    for raw, name in ((start_raw, start), (end_raw, end)):
        if normalize_name(raw) != name:
            notes.append(f"Note: '{raw}' was matched to '{name}'")

    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")

    try:
        config = PathfindingConfig(args.mode, args.max_transfers, preferred_lines)
        path = ShortestPath(data_manager.graph, data_manager.number_of(start), config)
        numbers, edges = path.path_with_edges(data_manager.number_of(end))
    except ValueError as exc:
        raise QueryError(f"Invalid query configuration: {exc}") from exc
    except Exception as exc:  # defensive: path calculation must not crash the CLI
        raise QueryError(f"Path calculation failed: {exc}") from exc

    if not numbers:
        if args.max_transfers is not None:
            raise QueryError(
                f"No route from '{start}' to '{end}' within {args.max_transfers} transfer(s)"
            )
        raise QueryError(f"No route found from '{start}' to '{end}'")

    try:
        route = build_route(data_manager, numbers, edges)
        summary = make_summary(route)
    except Exception as exc:  # defensive: fare/report calculation failure
        raise QueryError(f"Fare calculation failed: {exc}") from exc

    return start, end, route, summary, notes


def write_output(path, fmt, text, report, json_results):
    """Export one query result to the output file.

    Text results are appended. JSON results are accumulated and the file is
    rewritten as a single valid JSON array.
    """
    if fmt == "json":
        json_results.append(report)
        content = json.dumps(json_results, ensure_ascii=False, indent=2)
        mode = "w"
    else:
        content = text + "\n\n"
        mode = "a"
    with open(path, mode, encoding="utf-8") as handle:
        handle.write(content)


def run_data_check(data_manager):
    """Run the data integrity check and print the result. Returns an exit code."""
    issues = data_manager.check_integrity()
    if not issues:
        print("Data integrity check passed: no issues found.")
        return 0
    print(f"Data integrity check found {len(issues)} issue(s):")
    for index, issue in enumerate(issues, start=1):
        print(f"  {index}. {issue}")
    return 1


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    args = parse_args(argv)

    data_manager = DataManager()
    try:
        data_manager.load()
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_data_check(data_manager)

    preferred_lines = parse_line_preference(args.line_preference)
    known_lines = data_manager.all_lines()
    for line in preferred_lines:
        if line not in known_lines:
            print(f"Warning: line preference '{line}' is not a known line.")

    print("Beijing Subway fare calculator.")
    print("Enter a query as 'Starting Station; Ending Station' (or 'q' to quit).")

    json_results = []
    while True:
        try:
            text = input("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break

        stripped = text.strip()
        if not stripped:
            continue
        if stripped.lower() in EXIT_COMMANDS:
            break

        try:
            start, end, route, summary, notes = run_query(
                data_manager, stripped, args, preferred_lines
            )
        except QueryError as exc:
            print(f"Error: {exc}")
            continue

        query_info = {
            "start": start,
            "end": end,
            "mode": args.mode,
            "max_transfers": args.max_transfers,
            "line_preference": args.line_preference,
        }
        report = build_report_dict(query_info, route, summary)
        text_output = render_text(query_info, route, summary)

        for note in notes:
            print(note)
        if args.format == "json":
            console_output = json.dumps(report, ensure_ascii=False, indent=2)
        else:
            console_output = text_output
        print(console_output)

        if args.output_file:
            try:
                write_output(args.output_file, args.format, text_output, report, json_results)
            except OSError as exc:
                print(f"Error: could not write output file: {exc}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
