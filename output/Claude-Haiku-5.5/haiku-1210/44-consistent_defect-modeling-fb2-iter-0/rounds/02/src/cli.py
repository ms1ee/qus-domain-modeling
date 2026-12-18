"""Command-line interface for the Beijing Subway fare calculation system."""
import argparse
import sys

from data_loader import DataLoadError
from data_manager import DataManager
from fare_calculator import Sum_money
from models import StationNotFoundError
from path_report import PathReport, build_report
from pathfinding import (
    MODES,
    NoPathError,
    PathfindingConfig,
    PathfindingError,
    ShortestPath,
)

INPUT_SEPARATORS = (";", "；", ",", "，")
EXIT_COMMANDS = ("quit", "exit", "q")
FORMAT_ERROR_MSG = "Input format incorrect, please use 'Starting Station; Ending Station' format"
PROMPT = "Enter 'Starting Station; Ending Station' (or 'quit' to exit): "


class QueryError(Exception):
    """A user-facing error raised while processing a query."""


def build_arg_parser():
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI)."
    )
    parser.add_argument("--output_file", default=None,
                        help="Export query results to this file (appended per query).")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="Output format for query results.")
    parser.add_argument("--mode", choices=list(MODES), default="shortest_distance",
                        help="Path query mode.")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of transfers allowed.")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line(s), e.g. 'Line 1' (comma-separated for several).")
    parser.add_argument("--check_data", action="store_true",
                        help="Run data integrity checks and exit.")
    return parser


def parse_preferences(value):
    """Split a comma-separated line preference string into a list of names."""
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def parse_query(text):
    """Split 'Starting Station; Ending Station' into its two raw names.

    Raises:
        QueryError: If the input does not contain exactly one separator or
        either station part is empty.
    """
    stripped = text.strip()
    count = sum(stripped.count(sep) for sep in INPUT_SEPARATORS)
    if count != 1:
        raise QueryError(FORMAT_ERROR_MSG)
    sep = next(s for s in INPUT_SEPARATORS if s in stripped)
    start, end = (part.strip() for part in stripped.split(sep, 1))
    if not start or not end:
        raise QueryError(FORMAT_ERROR_MSG)
    return start, end


def resolve_station(network, raw_name, label):
    """Map a raw user name to an official station name.

    Returns:
        tuple[str, str | None]: (official name, note if fuzzily matched).
    """
    try:
        official, fuzzy = network.resolve_station(raw_name)
    except StationNotFoundError:
        raise QueryError(
            f"{label} station '{raw_name}' does not exist, please check the station name"
        )
    note = f"{label} station '{raw_name}' matched to nearest station '{official}'" if fuzzy else None
    return official, note


def run_query(network, raw_text, options):
    """Execute one query and return the structured report dictionary.

    Args:
        network: ``SubwayNetwork`` to query.
        raw_text: The raw query line typed by the user.
        options: dict with keys ``mode``, ``max_transfers``, ``preferred_lines``.

    Raises:
        QueryError: For any user-facing failure.
    """
    start_raw, end_raw = parse_query(raw_text)
    start, start_note = resolve_station(network, start_raw, "Starting")
    end, end_note = resolve_station(network, end_raw, "Ending")
    notes = [note for note in (start_note, end_note) if note]

    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")

    try:
        config = PathfindingConfig(
            mode=options["mode"],
            max_transfers=options["max_transfers"],
            preferred_lines=options["preferred_lines"],
        )
    except ValueError as exc:
        raise QueryError(str(exc))

    try:
        source_no = network.number_of(start)
        target_no = network.number_of(end)
        searcher = ShortestPath(network.graph, source_no, config)
        nodes, edges = searcher.path_with_edges(target_no)
    except NoPathError:
        limit = (f" within {config.max_transfers} transfers"
                 if config.max_transfers is not None else "")
        raise QueryError(f"No route found from '{start}' to '{end}'{limit}")
    except PathfindingError as exc:
        raise QueryError(f"Path calculation failed: {exc}")

    total = sum(edge.distance for edge in edges)
    try:
        fare = Sum_money(total)
    except (TypeError, ValueError) as exc:
        raise QueryError(f"Fare calculation failed: {exc}")

    query = {
        "raw_input": raw_text.strip(),
        "start_station": start,
        "end_station": end,
        "mode": config.mode,
        "max_transfers": config.max_transfers,
        "line_preference": config.preferred_lines,
        "notes": notes,
    }
    return build_report(query, network, nodes, edges, fare)


def export_report(path, rendered, written_paths):
    """Write a rendered report to a file; the first write per path truncates it."""
    mode = "a" if path in written_paths else "w"
    try:
        with open(path, mode, encoding="utf-8") as fh:
            fh.write(rendered + "\n")
    except OSError as exc:
        raise QueryError(f"Could not write output file '{path}': {exc}")
    written_paths.add(path)


def print_integrity(ok, errors, warnings):
    print("Data integrity check")
    print("-" * 40)
    if not errors and not warnings:
        print("No issues found.")
    for message in errors:
        print(f"[ERROR] {message}")
    for message in warnings:
        print(f"[WARNING] {message}")
    print("-" * 40)
    print("Result: PASSED" if ok else "Result: FAILED")


def main(argv=None):
    """CLI entry point. Returns a process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")
    preferred = parse_preferences(args.line_preference)

    manager = DataManager()
    try:
        network = manager.load()
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        ok, errors, warnings = manager.check_integrity()
        print_integrity(ok, errors, warnings)
        return 0 if ok else 1

    unknown = [line for line in preferred if line not in network.line_names()]
    for line in unknown:
        print(f"Warning: line preference '{line}' is not a known line; it will have no effect.")

    options = {
        "mode": args.mode,
        "max_transfers": args.max_transfers,
        "preferred_lines": preferred,
    }

    print("Beijing Subway Fare Calculation System")
    print(f"Stations: {len(network.station_names())}  Lines: {len(network.line_names())}")
    written_paths = set()

    while True:
        try:
            raw = input(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not raw.strip():
            continue
        if raw.strip().lower() in EXIT_COMMANDS:
            break
        try:
            report = run_query(network, raw, options)
            rendered = PathReport.from_report(report, args.format).content
            print(rendered)
            if args.output_file:
                export_report(args.output_file, rendered, written_paths)
        except QueryError as exc:
            print(f"Error: {exc}")
        except Exception as exc:  # defensive: keep the session alive
            print(f"Unexpected error while processing query: {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
