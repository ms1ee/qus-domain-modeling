"""Command-line interface: argument parsing, continuous query loop and output."""

import argparse
import re
import sys

from data_checker import check_subway_data
from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from fare_calculator import FareCalculationError
from network import LineNotFoundError, NetworkError, SubwayNetwork
from path_report import build_route_report, build_summary, format_json, format_text
from pathfinding import (
    MODE_COMPREHENSIVE,
    MODES,
    PathCalculationError,
    PathfindingConfig,
)

QUIT_WORDS = ("quit", "exit", "q")
SEPARATOR_RE = re.compile(r"[;,；，]")
FORMAT_ERROR_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class QueryError(Exception):
    """Raised for invalid user queries (format or logical errors)."""


def _non_negative_int(value):
    """argparse type for non-negative integers."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("must be a non-negative integer")
    return number


def build_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation system (interactive CLI).")
    parser.add_argument("--output_file", default=None,
                        help="write the latest query result to this file")
    parser.add_argument("--format", dest="fmt", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(MODES), default=MODE_COMPREHENSIVE,
                        help="path query mode (default: comprehensive)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), e.g. 'Line 1' (comma separated for several)")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def parse_query(text):
    """Split a 'Starting Station; Ending Station' query into two station texts.

    Raises:
        QueryError: if the input does not contain exactly two non-empty parts.
    """
    parts = [part.strip() for part in SEPARATOR_RE.split(text)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise QueryError(FORMAT_ERROR_MESSAGE)
    return parts[0], parts[1]


def process_query(network, text, config, fmt):
    """Resolve, validate and answer one query.

    Returns:
        (list[str], str, dict): notes about name matching, rendered output, report.
    """
    start_input, end_input = parse_query(text)
    start = network.resolve_station(start_input, role="Starting")
    end = network.resolve_station(end_input, role="Ending")

    notes = []
    if start != start_input:
        notes.append(f"Starting station '{start_input}' interpreted as '{start}'")
    if end != end_input:
        notes.append(f"Ending station '{end_input}' interpreted as '{end}'")
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")

    report = build_route_report(network, start, end, config,
                                start_input=start_input, end_input=end_input)
    rendered = format_json(report) if fmt == "json" else format_text(report)
    return notes, rendered, report


def run_query_loop(network, config, fmt, output_file, input_func=input, out=print):
    """Run the continuous query cycle until the user quits or input ends.

    Returns:
        int: process exit code (0 on normal termination).
    """
    out("Enter a query as 'Starting Station; Ending Station' (type 'quit' to exit).")
    while True:
        try:
            raw = input_func("> ")
        except (EOFError, KeyboardInterrupt):
            out("")
            break
        text = (raw or "").strip()
        if not text:
            continue
        if text.lower() in QUIT_WORDS:
            break
        try:
            notes, rendered, _ = process_query(network, text, config, fmt)
        except QueryError as exc:
            out(f"Error: {exc}")
            continue
        except (NetworkError, PathCalculationError, FareCalculationError) as exc:
            out(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: never crash the interactive loop
            out(f"Unexpected error while processing the query: {exc}")
            continue

        for note in notes:
            out(f"Note: {note}")
        out(rendered)

        if output_file:
            try:
                with open(output_file, "w", encoding="utf-8") as handle:
                    handle.write(rendered + "\n")
                out(f"Result written to {output_file}")
            except OSError as exc:
                out(f"Error: could not write output file '{output_file}': {exc}")
    return 0


def _parse_preferences(network, raw):
    """Resolve the --line_preference argument into official line names."""
    if not raw:
        return []
    resolved = []
    for item in raw.split(","):
        item = item.strip()
        if not item:
            continue
        resolved.append(network.resolve_line(item))
    return resolved


def main(argv=None, input_func=input, out=print):
    """Program entry point.

    Returns:
        int: process exit code.
    """
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        ok, report_text = check_subway_data(data)
        out(report_text)
        return 0 if ok else 1

    try:
        network = SubwayNetwork(data)
    except Exception as exc:
        print(f"Error: failed to build the subway network: {exc}", file=sys.stderr)
        return 1

    try:
        preferences = _parse_preferences(network, args.line_preference)
    except LineNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    try:
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                                   preferred_lines=preferences)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    out("Beijing Subway Fare Calculation System")
    out(f"Mode: {args.mode}, format: {args.fmt}"
        + (f", max transfers: {args.max_transfers}" if args.max_transfers is not None else "")
        + (f", line preference: {', '.join(preferences)}" if preferences else ""))
    return run_query_loop(network, config, args.fmt, args.output_file,
                          input_func=input_func, out=out)
