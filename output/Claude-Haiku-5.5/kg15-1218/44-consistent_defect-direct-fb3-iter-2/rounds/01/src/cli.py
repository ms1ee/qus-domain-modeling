"""Command-line interface of the Beijing Subway fare calculation system."""

import argparse
import json
import re
import sys
import unicodedata

from data_checker import check_network_integrity
from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from fare_calculator import FareCalculationError
from network import StationNotFoundError, SubwayNetwork
from path_report import build_path_report, render_text
from pathfinding import VALID_MODES, PathCalculationError, PathfindingConfig, query_path

EXIT_WORDS = {"q", "quit", "exit"}


class QueryError(Exception):
    """A user-facing error raised while processing a query."""


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="beijing_subway_fare",
        description="Beijing Subway fare calculation system. "
                    "Enter queries as 'Starting Station; Ending Station'.",
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def parse_query(text):
    """Split a query into (starting station, ending station).

    Accepts ';' or ',' (including full-width variants) as separator.

    Raises:
        QueryError: if the format is incorrect.
    """
    normalized = unicodedata.normalize("NFKC", text)
    parts = re.split(r"[;,]", normalized)
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise QueryError(
            "Input format incorrect, please use 'Starting Station; Ending Station' format"
        )
    return parts[0].strip(), parts[1].strip()


def _resolve(network, query, role):
    """Resolve a station name or raise a user-facing error."""
    try:
        return network.resolve_station(query)
    except StationNotFoundError:
        raise QueryError(
            f"{role} station '{query}' does not exist, please check the station name"
        ) from None


def process_query(text, network, config):
    """Process one 'Start; End' query and return the report dictionary.

    Raises:
        QueryError: for any user-facing failure.
    """
    start_query, end_query = parse_query(text)
    start = _resolve(network, start_query, "Starting")
    end = _resolve(network, end_query, "Ending")

    if start.number == end.number:
        raise QueryError("Starting station cannot be the same as the ending station")

    notes = []
    for match in (start, end):
        if not match.exact:
            notes.append(
                f"'{match.query}' is not an exact station name; "
                f"matched to nearest station '{match.name}'"
            )

    try:
        result = query_path(network.graph, start.number, end.number, config)
    except PathCalculationError as exc:
        raise QueryError(f"Path calculation failed: {exc}") from exc
    if not result.reachable:
        raise QueryError(f"No route found from '{start.name}' to '{end.name}' with current settings")

    try:
        return build_path_report(network, result, config, start.name, end.name, notes)
    except (FareCalculationError, ValueError) as exc:
        raise QueryError(f"Fare calculation failed: {exc}") from exc


def render_report(report, fmt, compact=False):
    """Render a report dictionary in the requested format."""
    if fmt == "json":
        return json.dumps(report, ensure_ascii=False, indent=None if compact else 2)
    return render_text(report)


def write_output(path, content):
    """Append rendered content (plus newline) to the output file."""
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(content + "\n")


def main(argv=None):
    """CLI entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        network = SubwayNetwork(load_subway_data(DATA_FILE_PATH))
    except (DataLoadError, KeyError, TypeError, ValueError, AttributeError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = check_network_integrity(network)
        print(report.render())
        return 0 if report.passed else 1

    preferred = []
    if args.line_preference and args.line_preference.strip():
        preferred = [args.line_preference.strip()]
    config = PathfindingConfig(args.mode, args.max_transfers, preferred)
    try:
        config.validate()
    except ValueError as exc:
        parser.error(str(exc))
    if preferred and preferred[0] not in network.all_lines():
        print(f"Warning: line preference '{preferred[0]}' is not a known line", file=sys.stderr)

    print("Beijing Subway fare calculator. Enter 'Starting Station; Ending Station' "
          "(or 'q' to quit).")
    while True:
        try:
            raw = input("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break

        try:
            report = process_query(text, network, config)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # last-resort guard keeps the interactive loop alive
            print(f"Error: unexpected failure while processing query: {exc}")
            continue

        print(render_report(report, args.format))

        if args.output_file:
            try:
                write_output(args.output_file, render_report(report, args.format, compact=True)
                             if args.format == "json" else render_text(report))
            except OSError as exc:
                print(f"Error: could not write output file: {exc}", file=sys.stderr)

    return 0
