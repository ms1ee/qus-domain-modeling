"""
Command-line interface for the Beijing Subway fare calculation system.

Supports an interactive, continuous query loop, input validation with clear
error messages, result export and a data integrity check mode.
"""

import argparse
import re
import sys

from models import DataError, InvalidQueryError, Query, SubwayError
from network import SubwayNetwork
from pathfinding import MODE_COMPREHENSIVE, MODES
from visualization import FORMAT_JSON, FORMAT_TEXT, export_report, generate_report

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_COMMANDS = ("q", "quit", "exit")

# Accepts ';' and ',' (and their full-width forms) as separators.
QUERY_SEPARATOR_PATTERN = re.compile(r"[;,\uff1b\uff0c]")
LINE_SEPARATOR_PATTERN = re.compile(r"[,;\uff1b\uff0c]")


def parse_query_text(raw_text):
    """
    Split a query of the form 'Starting Station; Ending Station'.

    Returns:
        tuple: (starting station text, ending station text)

    Raises:
        InvalidQueryError: If the format is incorrect.
    """
    if raw_text is None or not raw_text.strip():
        raise InvalidQueryError(INPUT_FORMAT_MESSAGE)
    parts = [part.strip() for part in QUERY_SEPARATOR_PATTERN.split(raw_text)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise InvalidQueryError(INPUT_FORMAT_MESSAGE)
    return parts[0], parts[1]


def parse_line_preference(value):
    """Split a comma-separated line preference string into a list of line names."""
    if not value:
        return []
    return [part.strip() for part in LINE_SEPARATOR_PATTERN.split(value) if part.strip()]


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI)."
    )
    parser.add_argument("--output_file", default=None,
                        help="export query results to this file")
    parser.add_argument("--format", dest="format", choices=(FORMAT_TEXT, FORMAT_JSON),
                        default=FORMAT_TEXT, help="output format (default: text)")
    parser.add_argument("--mode", choices=MODES, default=MODE_COMPREHENSIVE,
                        help="path query mode (default: comprehensive)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), e.g. 'Line 1' (comma-separated for several)")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def answer_query(network, raw_text, mode, max_transfers, line_preference, output_format):
    """
    Process one query end to end.

    Returns:
        tuple: (PathReport, list of notice strings)

    Raises:
        SubwayError subclasses on invalid input or failed computation.
    """
    start_raw, end_raw = parse_query_text(raw_text)
    notices = []

    start, start_corrected = network.resolve_station(start_raw, "Starting")
    end, end_corrected = network.resolve_station(end_raw, "Ending")
    if start_corrected:
        notices.append(f"Starting station '{start_raw}' matched to nearest station '{start}'")
    if end_corrected:
        notices.append(f"Ending station '{end_raw}' matched to nearest station '{end}'")

    route = network.plan_route(start, end, mode, max_transfers, line_preference)
    query = Query(
        raw_input=raw_text.strip(),
        start_station=start,
        end_station=end,
        mode=mode,
        max_transfers=max_transfers,
        line_preference=",".join(line_preference) if line_preference else None,
    )
    report = generate_report(query, route, output_format)
    return report, notices


def run_session(network, args, input_func=input, out=None, err=None):
    """
    Run the continuous query loop until the user quits.

    Returns:
        int: Process exit code (0 on normal exit).
    """
    out = out or sys.stdout
    err = err or sys.stderr

    preferred = parse_line_preference(args.line_preference)
    for line in preferred:
        if line not in network.lines:
            print(f"Warning: line '{line}' is not a known line", file=err)

    print("Beijing Subway Fare Calculator", file=out)
    print("Enter 'Starting Station; Ending Station' (or 'q' to quit).", file=out)

    appended = False
    while True:
        try:
            raw = input_func("Query> ")
        except (EOFError, KeyboardInterrupt):
            print("", file=out)
            break

        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break

        try:
            report, notices = answer_query(
                network, text, args.mode, args.max_transfers, preferred, args.format
            )
        except SubwayError as exc:
            print(f"Error: {exc}", file=err)
            continue
        except Exception as exc:  # Defensive: keep the session alive on unexpected failures.
            print(f"Error: unexpected failure while processing the query: {exc}", file=err)
            continue

        for notice in notices:
            print(f"Notice: {notice}", file=out)
        print(report.content, file=out)

        if args.output_file:
            try:
                export_report(report, args.output_file, append=appended)
                appended = True
                print(f"Result saved to {report.output_file}", file=out)
            except OSError as exc:
                print(f"Error: cannot write output file: {exc}", file=err)
    return 0


def run_integrity_check(network, out=None):
    """Print the integrity check results and return the exit code."""
    out = out or sys.stdout
    result = network.check_integrity()
    for message in result.messages:
        print(message, file=out)
    print("Data integrity check PASSED" if result.passed else "Data integrity check FAILED",
          file=out)
    return 0 if result.passed else 1


def main(argv=None):
    """Entry point for the CLI. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must not be negative")

    try:
        network = SubwayNetwork.load_default()
    except (DataError, OSError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_integrity_check(network)

    return run_session(network, args)
