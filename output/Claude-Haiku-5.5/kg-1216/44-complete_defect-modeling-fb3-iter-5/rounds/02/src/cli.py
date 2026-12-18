"""Command-line interface: argument parsing, input validation and query loop."""

import argparse
import sys

from data_loader import DATA_FILE_PATH
from data_manager import DataManager
from integrity import IntegrityChecker
from pathfinding import VALID_MODES, PathfindingConfig
from query_service import QueryError, run_query
from report import build_report

PROMPT = "Enter query as 'Starting Station; Ending Station' (or 'quit' to exit): "
EXIT_WORDS = {"q", "quit", "exit"}


class CLIInputError(Exception):
    """Raised for invalid user input (format, unknown stations, same station)."""


def _non_negative_int(text):
    """argparse type: parse a non-negative integer."""
    try:
        value = int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: '{text}'") from exc
    if value < 0:
        raise argparse.ArgumentTypeError("value must not be negative")
    return value


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI).")
    parser.add_argument("--output_file", default=None,
                        help="export the latest query result to this file "
                             "(overwritten on each query)")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name(s), comma separated, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser.parse_args(argv)


def parse_line_preference(value):
    """Split a comma-separated line preference string into a list of names."""
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def build_config(args):
    """Create a PathfindingConfig from parsed command-line arguments."""
    return PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=parse_line_preference(args.line_preference),
    )


def parse_query_input(text):
    """Split 'Starting Station; Ending Station' into two stripped names.

    Raises:
        CLIInputError: If the format is incorrect.
    """
    message = "Input format incorrect, please use 'Starting Station; Ending Station' format"
    if text.count(";") != 1:
        raise CLIInputError(message)
    start, end = (part.strip() for part in text.split(";"))
    if not start or not end:
        raise CLIInputError(message)
    return start, end


def resolve_stations(manager, start, end):
    """Validate and standardize station names.

    Returns:
        tuple: (official starting station, official ending station)

    Raises:
        CLIInputError: If a station does not exist or both stations are equal.
    """
    official_start = manager.normalize_station(start)
    if official_start is None:
        raise CLIInputError(
            f"Starting station '{start}' does not exist, please check the station name")
    official_end = manager.normalize_station(end)
    if official_end is None:
        raise CLIInputError(
            f"Ending station '{end}' does not exist, please check the station name")
    if official_start == official_end:
        raise CLIInputError("Starting station cannot be the same as the ending station")
    return official_start, official_end


def _write_output(path, content):
    """Write report content to a file."""
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)
        if not content.endswith("\n"):
            fh.write("\n")


def run_session(manager, args, input_func=input, out=None, err=None):
    """Run the continuous query loop until the user quits or input ends.

    Args:
        manager: DataManager instance.
        args: Parsed command-line arguments.
        input_func: Function used to read user input (injectable for testing).
        out: Output stream for reports (defaults to sys.stdout).
        err: Output stream for errors (defaults to sys.stderr).

    Returns:
        int: Process exit code.
    """
    out = out or sys.stdout
    err = err or sys.stderr
    try:
        base_config = build_config(args)
    except ValueError as exc:
        print(f"Error: {exc}", file=err)
        return 2

    while True:
        try:
            raw_line = input_func(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print("", file=out)
            break
        text = raw_line.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break

        try:
            start, end = parse_query_input(text)
            official_start, official_end = resolve_stations(manager, start, end)
            config = PathfindingConfig(base_config.mode, base_config.max_transfers,
                                       base_config.preferred_lines)
            result = run_query(manager, official_start, official_end, config)
            report = build_report(result, args.format)
        except (CLIInputError, QueryError, ValueError) as exc:
            print(f"Error: {exc}", file=err)
            continue

        print(report.content, file=out)
        if args.output_file:
            try:
                _write_output(args.output_file, report.content)
                print(f"Result exported to {args.output_file}", file=out)
            except OSError as exc:
                print(f"Error: failed to write output file: {exc}", file=err)
    return 0


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    args = parse_args(argv)

    try:
        manager = DataManager(DATA_FILE_PATH)
    except (OSError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        checker = IntegrityChecker(manager)
        checker.run()
        for line in checker.report_lines():
            print(line)
        return 0 if checker.passed else 1

    unknown = [p for p in parse_line_preference(args.line_preference)
               if p not in manager.lines()]
    for name in unknown:
        print(f"Warning: preferred line '{name}' is not in the dataset", file=sys.stderr)

    print("Beijing Subway Fare Calculation System")
    print("Enter 'Starting Station; Ending Station' to query, 'quit' to exit.")
    return run_session(manager, args)
