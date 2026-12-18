"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse

from data_loader import load_subway_data
from integrity import DEFAULT_DISTANCE_TOLERANCE_METERS, DataIntegrityChecker
from network import SubwayNetwork
from pathfinding import SHORTEST_DISTANCE, VALID_MODES
from query import Query, QueryError, QueryService, parse_query_text
from report import build_report

EXIT_WORDS = {"q", "quit", "exit"}
PROMPT = "Enter query 'Starting Station; Ending Station' (or 'q' to quit): "


def build_parser():
    """Create the argument parser for the CLI."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation and route query system"
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name(s), comma separated, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser


def parse_line_preference(value, network):
    """Validate and standardize the --line_preference value against known lines."""
    if not value:
        return []
    official = {name.casefold(): name for name in network.line_names()}
    result = []
    for part in str(value).split(","):
        text = " ".join(part.split())
        if not text:
            continue
        key = text.casefold()
        if key not in official:
            raise ValueError(f"Unknown line '{text}' for --line_preference")
        if official[key] not in result:
            result.append(official[key])
    return result


def run_check(data):
    """Run the data integrity check and print the result. Returns an exit code."""
    checker = DataIntegrityChecker(
        coverage_required=True,
        distance_tolerance_meters=DEFAULT_DISTANCE_TOLERANCE_METERS,
    )
    report = checker.check(data)
    print(report.format())
    return 0 if report.ok else 1


def run_query_loop(service, args, preferred, input_func=input, output=print):
    """Repeatedly read and answer queries until the user quits. Returns an exit code."""
    output("Beijing Subway fare calculator. Type 'q' to quit.")
    while True:
        try:
            text = input_func(PROMPT)
        except (EOFError, KeyboardInterrupt):
            output("")
            return 0

        text = text.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            return 0

        try:
            start, end = parse_query_text(text)
            query = Query(
                start_station=start,
                end_station=end,
                mode=args.mode,
                max_transfers=args.max_transfers,
                line_preference=preferred,
            )
            route = service.run(query)
            report = build_report(route, args.format, args.output_file)
        except QueryError as exc:
            output(f"Error: {exc}")
            continue
        except Exception as exc:  # last-resort guard so the session keeps running
            output(f"Unexpected error while processing the query: {exc}")
            continue

        output(report.content)
        if args.output_file:
            try:
                report.save(args.output_file)
                output(f"Result appended to {args.output_file}")
            except OSError as exc:
                output(f"Error: cannot write output file '{args.output_file}': {exc}")


def main(argv=None):
    """CLI entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        data = load_subway_data()
    except (OSError, ValueError) as exc:
        print(f"Error: cannot load subway data: {exc}")
        return 1

    if args.check_data:
        return run_check(data)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        network = SubwayNetwork(data)
    except ValueError as exc:
        print(f"Error: invalid subway data: {exc}")
        return 1

    try:
        preferred = parse_line_preference(args.line_preference, network)
    except ValueError as exc:
        parser.error(str(exc))

    service = QueryService(network)
    return run_query_loop(service, args, preferred)
