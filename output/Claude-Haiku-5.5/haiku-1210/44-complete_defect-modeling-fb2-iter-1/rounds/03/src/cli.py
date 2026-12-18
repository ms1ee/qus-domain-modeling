"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import sys

from .data_check import check_network
from .data_loader import DataLoadError
from .network import NetworkError, SubwayNetwork
from .pathfinding import VALID_MODES, PathfindingConfig, PathNotFoundError
from .query_service import QueryError, QueryService
from .report import render


FORMAT_HINT = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_WORDS = ("quit", "exit", "q")


class InputFormatError(Exception):
    """Raised when a query line does not follow the 'Start; End' format."""


def parse_query_input(text):
    """Split 'Starting Station; Ending Station' into two stripped station names."""
    if text.count(";") != 1:
        raise InputFormatError(FORMAT_HINT)
    start, end = (part.strip() for part in text.split(";"))
    if not start or not end:
        raise InputFormatError(FORMAT_HINT)
    return start, end


def build_arg_parser():
    """Create the argument parser for the CLI."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway shortest path and fare calculator.",
    )
    parser.add_argument(
        "--output_file", default=None,
        help="append query results to this file in addition to the console",
    )
    parser.add_argument(
        "--format", choices=("text", "json"), default="text",
        help="output format (default: text)",
    )
    parser.add_argument(
        "--mode", choices=VALID_MODES, default="shortest_distance",
        help="path query mode (default: shortest_distance)",
    )
    parser.add_argument(
        "--max_transfers", type=int, default=None,
        help="maximum number of transfers allowed",
    )
    parser.add_argument(
        "--line_preference", default=None,
        help="preferred line name, e.g. 'Line 1'",
    )
    parser.add_argument(
        "--check_data", action="store_true",
        help="run the data integrity check and exit",
    )
    return parser


def _run_data_check(network):
    """Execute the data integrity check and print the result."""
    result = check_network(network)
    status = "PASSED" if result.passed else "FAILED"
    print(f"Data integrity check: {status}")
    print(f"Checked at: {result.checked_at}")
    for issue in result.issues:
        print(f"  - {issue}")
    return 0 if result.passed else 1


def _write_output(path, content):
    """Append a rendered result to the output file."""
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n")


def run_interactive(service, config, fmt, output_file=None, input_func=input):
    """Run the continuous query loop until the user quits or input ends."""
    print("Beijing Subway Fare Calculator")
    print("Enter a query as 'Starting Station; Ending Station' ('quit' to exit).")
    while True:
        try:
            raw = input_func("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break
        try:
            start, end = parse_query_input(text)
            result = service.query(start, end, config)
            content = render(result, fmt)
        except InputFormatError as exc:
            print(f"Error: {exc}")
            continue
        except NetworkError as exc:
            print(f"Error: {exc}")
            continue
        except PathNotFoundError as exc:
            print(f"Error: {exc}")
            continue
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except (ValueError, KeyError) as exc:
            print(f"Error: unexpected problem while processing the query: {exc}")
            continue

        print(content)
        if output_file:
            try:
                _write_output(output_file, content)
            except OSError as exc:
                print(f"Error: cannot write output file '{output_file}': {exc}")
    return 0


def main(argv=None):
    """CLI entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        network = SubwayNetwork()
    except (DataLoadError, NetworkError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return _run_data_check(network)

    preferred = []
    if args.line_preference:
        try:
            preferred = [network.resolve_line_name(args.line_preference)]
        except NetworkError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2

    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    service = QueryService(network)
    return run_interactive(service, config, args.format, args.output_file)


if __name__ == "__main__":
    sys.exit(main())
