"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import sys

from data_loader import DataLoadError
from integrity import run_integrity_check
from network import SubwayNetwork
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig
from query import QueryError, RouteQueryService, parse_line_preference, parse_query_input
from report import render

EXIT_WORDS = ("q", "quit", "exit")


def _non_negative_int(value):
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("must be a non-negative integer")
    return number


def build_parser() -> argparse.ArgumentParser:
    """Create the argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation and route query system.")
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="comma-separated preferred line names, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def _emit(text, output_file):
    """Print a result and optionally append it to the output file."""
    print(text)
    if output_file:
        try:
            with open(output_file, "a", encoding="utf-8") as fh:
                fh.write(text + "\n\n")
        except OSError as exc:
            print(f"Warning: could not write to '{output_file}': {exc}", file=sys.stderr)


def _run_loop(service, config, fmt, output_file):
    """Interactive continuous query loop."""
    print("Beijing Subway fare query. Enter 'Starting Station; Ending Station' (or 'q' to quit).")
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
            start, end = parse_query_input(text)
            result = service.query(start, end, config)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: never let one query stop the session
            print(f"Error: unexpected failure during path calculation: {exc}")
            continue

        try:
            rendered = render(result, fmt, for_file=False)
            file_text = render(result, fmt, for_file=True)
        except Exception as exc:
            print(f"Error: failed to render result: {exc}")
            continue
        print(rendered)
        if output_file:
            try:
                with open(output_file, "a", encoding="utf-8") as fh:
                    fh.write(file_text + "\n")
            except OSError as exc:
                print(f"Warning: could not write to '{output_file}': {exc}", file=sys.stderr)


def main(argv=None) -> int:
    """Entry point. Returns the process exit code."""
    args = build_parser().parse_args(argv)

    try:
        network = SubwayNetwork.from_file()
    except (DataLoadError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        ok, messages = run_integrity_check(network)
        for message in messages:
            print(message)
        print("Data integrity check passed." if ok else "Data integrity check failed.")
        return 0 if ok else 1

    preferred = parse_line_preference(args.line_preference)
    known_lines = set(network.line_names())
    unknown = [line for line in preferred if line not in known_lines]
    if unknown:
        print(f"Error: unknown line preference: {', '.join(unknown)}", file=sys.stderr)
        return 2

    try:
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                                   preferred_lines=preferred)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    service = RouteQueryService(network)
    _run_loop(service, config, args.format, args.output_file)
    return 0


if __name__ == "__main__":
    sys.exit(main())
