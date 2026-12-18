"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import re
import sys

from data_loader import DataLoadError
from pathfinding import MODE_COMPREHENSIVE, VALID_MODES, PathfindingConfig
from route_planner import QueryError, RouteError, plan_route, validate_query
from route_report import render, render_collection
from subway_network import SubwayNetwork

EXIT_WORDS = {"q", "quit", "exit"}


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (interactive CLI)."
    )
    parser.add_argument("--output_file", default=None,
                        help="export query results to this file")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_COMPREHENSIVE,
                        help="path query mode (default: comprehensive)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), e.g. 'Line 1' (comma separated for several)")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser


def resolve_line_preferences(network, text) -> list:
    """Parse and standardise a comma-separated line preference string.

    Raises:
        QueryError: If a named line does not exist.
    """
    if not text:
        return []
    result = []
    for raw in re.split(r"[,，;；]", text):
        raw = raw.strip()
        if not raw:
            continue
        official = network.standardize_line(raw)
        if official is None:
            raise QueryError(f"line '{raw}' does not exist in the subway data")
        if official not in result:
            result.append(official)
    return result


def print_integrity_report(report) -> None:
    """Print the result of ``SubwayNetwork.check_integrity``."""
    print("Data integrity check")
    print(f"  Stations:    {report['stations']}")
    print(f"  Connections: {report['connections']}")
    print(f"  Errors:      {len(report['errors'])}")
    for message in report["errors"]:
        print(f"    [ERROR] {message}")
    print(f"  Warnings:    {len(report['warnings'])}")
    for message in report["warnings"]:
        print(f"    [WARN]  {message}")
    print("Result: " + ("FAILED" if report["errors"] else "PASSED"))


def write_output_file(path, results, fmt) -> None:
    """Write all results of the session to ``path`` (overwrites the file)."""
    content = render_collection(results, fmt)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)


def interactive_loop(network, config, fmt, output_file) -> None:
    """Run the continuous query loop until the user quits or input ends."""
    results = []
    print("Beijing Subway fare calculator")
    print("Enter a query as 'Starting Station; Ending Station' (or 'quit' to exit).")
    while True:
        try:
            line = input("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = line.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break
        try:
            start, end = validate_query(network, text)
            result = plan_route(network, start, end, config)
        except (QueryError, RouteError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            continue
        except Exception as exc:  # last-resort guard so the session keeps running
            print(f"Unexpected error while processing query: {exc}", file=sys.stderr)
            continue

        print(render(result, fmt))
        results.append(result)

        if output_file:
            try:
                write_output_file(output_file, results, fmt)
            except OSError as exc:
                print(f"Warning: cannot write output file '{output_file}': {exc}",
                      file=sys.stderr)


def main(argv=None) -> int:
    """Entry point. Returns a process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        network = SubwayNetwork()
    except (DataLoadError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = network.check_integrity()
        print_integrity_report(report)
        return 1 if report["errors"] else 0

    try:
        preferred = resolve_line_preferences(network, args.line_preference)
        config = PathfindingConfig(args.mode, args.max_transfers, preferred)
    except (QueryError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    interactive_loop(network, config, args.format, args.output_file)
    return 0
