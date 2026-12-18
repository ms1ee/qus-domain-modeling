"""Command-line interface: argument parsing, interactive query loop and output export."""

import argparse
import sys

from data_loader import load_subway_data, DataLoadError
from models import SubwayNetwork
from pathfinding import PathfindingConfig, VALID_MODES
from query_service import QueryService, QueryError
from report import format_result, MODE_LABELS
from data_manager import check_integrity

EXIT_WORDS = {"quit", "exit", "q"}


def build_parser():
    """Create the argument parser for the program."""
    parser = argparse.ArgumentParser(
        prog="beijing_subway_fare",
        description="Beijing Subway fare calculation system (interactive CLI).")
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", dest="fmt", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name(s), comma separated, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def parse_preference(value):
    """Convert the --line_preference argument into a list of line names."""
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def write_output(path, content):
    """Append rendered query output to a file."""
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n")


def interactive_loop(service, config, fmt, output_file, input_fn=input, output_fn=print):
    """Read queries until the user quits. Each error is reported and the loop continues."""
    output_fn("Enter a query as 'Starting Station; Ending Station' "
              "(type 'quit' to exit).")
    while True:
        try:
            raw = input_fn("Query> ")
        except (EOFError, KeyboardInterrupt):
            output_fn("")
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break
        try:
            result = service.query(text, config)
            content = format_result(result, fmt)
        except QueryError as exc:
            output_fn(f"Error: {exc}")
            continue
        except Exception as exc:  # last-resort protection so the session keeps running
            output_fn(f"Unexpected error while processing query: {exc}")
            continue

        output_fn(content)
        if output_file:
            try:
                write_output(output_file, content)
            except OSError as exc:
                output_fn(f"Warning: could not write output file '{output_file}': {exc}")
    output_fn("Goodbye.")


def main(argv=None):
    """Program entry point. Returns a process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=parse_preference(args.line_preference),
        )
    except ValueError as exc:
        print(f"Invalid argument: {exc}", file=sys.stderr)
        return 2

    try:
        data = load_subway_data()
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = check_integrity(data)
        print(report.render())
        return 0 if report.ok else 1

    network = SubwayNetwork.from_data(data)
    service = QueryService(network)
    print(f"Beijing Subway fare system loaded: {len(network.station_to_number)} stations, "
          f"{len(network.lines)} lines.")
    print(f"Mode: {MODE_LABELS.get(config.mode, config.mode)}; "
          f"max transfers: {config.max_transfers if config.max_transfers is not None else 'unlimited'}; "
          f"line preference: {', '.join(config.preferred_lines) or 'none'}")
    interactive_loop(service, config, args.fmt, args.output_file)
    return 0
