"""
Command-line interface for the Beijing Subway fare calculation system.

Supports interactive continuous queries in the form
"Starting Station; Ending Station", input validation, multi-level error
handling, file export and the --check_data integrity check.
"""

import argparse
import json
import re
import sys

from data_loader import DATA_FILE_PATH, load_subway_data
from fare_calculator import Sum_money  # noqa: F401  (fare is computed via summarize)
from integrity import check_integrity, format_integrity_report
from models import SubwayDataError
from network import SubwayNetwork
from pathfinding import MODE_COMPREHENSIVE, VALID_MODES, NoRouteError, PathfindingConfig
from report import build_report, summarize, write_report_file
from route import plan_route

FORMAT_CHOICES = ("text", "json")
EXIT_WORDS = ("q", "quit", "exit")
SEPARATOR_PATTERN = re.compile(r"[;；,，]")
FORMAT_ERROR = "Input format incorrect, please use 'Starting Station; Ending Station' format"
PROMPT = "Enter query 'Starting Station; Ending Station' (or 'q' to quit): "
RECORD_SEPARATOR = "-" * 40


class QueryError(Exception):
    """Raised for invalid user queries (format, unknown station, same station)."""


def parse_query_input(text):
    """
    Split a query string into (starting, ending) raw station names.

    Raises:
        QueryError: If the input does not contain exactly two non-empty parts.
    """
    parts = SEPARATOR_PATTERN.split(text)
    if len(parts) != 2:
        raise QueryError(FORMAT_ERROR)
    start, end = (part.strip() for part in parts)
    if not start or not end:
        raise QueryError(FORMAT_ERROR)
    return start, end


def resolve_station(network, raw, role):
    """Standardize a station name or raise QueryError if it does not exist."""
    name = network.standardize_station_name(raw)
    if name is None:
        raise QueryError(f"{role} station '{raw}' does not exist, please check the station name")
    return name


def _save_report(report, output_file, state):
    """Export a report to file; JSON results are kept as one array document."""
    if report.format == "json":
        state["json_records"].append(json.loads(report.content))
        content = json.dumps(state["json_records"], ensure_ascii=False, indent=2) + "\n"
        write_report_file(output_file, content, append=False)
    else:
        content = report.content + "\n" + RECORD_SEPARATOR + "\n"
        write_report_file(output_file, content, append=state["written"])
    state["written"] = True
    report.output_file_path = output_file


def run_query_loop(network, config, fmt, output_file=None,
                   input_func=input, output_func=print):
    """
    Process queries until the user quits or input ends.

    Returns:
        int: Number of successful queries.
    """
    state = {"written": False, "json_records": []}
    successes = 0
    while True:
        try:
            raw = input_func(PROMPT)
        except (EOFError, KeyboardInterrupt):
            output_func("")
            break
        text = raw.strip()
        if not text:
            continue
        if text.casefold() in EXIT_WORDS:
            break
        try:
            start_raw, end_raw = parse_query_input(text)
            start = resolve_station(network, start_raw, "Starting")
            end = resolve_station(network, end_raw, "Ending")
            if start == end:
                raise QueryError("Starting station cannot be the same as the ending station")
            route = plan_route(network, start, end, config)
            summary = summarize(route)
            report = build_report(route, summary, fmt)
        except QueryError as exc:
            output_func(f"Error: {exc}")
            continue
        except NoRouteError:
            output_func(f"Error: no route found between '{start_raw}' and '{end_raw}' "
                        f"under the current settings (try raising --max_transfers)")
            continue
        except (ValueError, SubwayDataError) as exc:
            output_func(f"Error: unable to calculate route or fare: {exc}")
            continue

        output_func(report.content)
        successes += 1

        if output_file:
            try:
                _save_report(report, output_file, state)
                output_func(f"Result saved to {output_file}")
            except OSError as exc:
                output_func(f"Error: could not write output file: {exc}")
    return successes


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation system (Dijkstra-based route planning).",
    )
    parser.add_argument("--output_file", default=None,
                        help="Export query results to this file.")
    parser.add_argument("--format", choices=FORMAT_CHOICES, default="text",
                        help="Output format: text or json (default: text).")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_COMPREHENSIVE,
                        help="Path query mode (default: comprehensive).")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of transfers allowed.")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line name, e.g. 'Line 1'.")
    parser.add_argument("--check_data", action="store_true",
                        help="Run the data integrity check and exit.")
    return parser


def load_network():
    """Load the dataset file and build the SubwayNetwork."""
    data = load_subway_data(DATA_FILE_PATH)
    return SubwayNetwork(data, DATA_FILE_PATH)


def main(argv=None):
    """Entry point. Returns a process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        network = load_network()
    except (OSError, ValueError, SubwayDataError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = check_integrity(network)
        print(format_integrity_report(report))
        return 0 if report.passed else 1

    preferred = None
    if args.line_preference:
        line = network.standardize_line_name(args.line_preference)
        if line is None:
            print(f"Warning: line '{args.line_preference}' not found; line preference ignored.",
                  file=sys.stderr)
        else:
            preferred = [line]

    try:
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                                   preferred_lines=preferred)
    except ValueError as exc:
        parser.error(str(exc))

    print("Beijing Subway fare calculator. Type 'q' to quit.")
    run_query_loop(network, config, args.format, args.output_file)
    return 0
