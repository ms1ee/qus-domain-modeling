"""Command-line entry point for the Beijing Subway fare calculation system.

Usage examples:
    python src/main.py
    python src/main.py --mode least_transfer --format json --output_file out/route.json
    python src/main.py --max_transfers 2 --line_preference "Line 1"
    python src/main.py --check_data
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_loader import build_network, load_subway_data  # noqa: E402
from data_manager import run_data_check  # noqa: E402
from models import DataLoadError, SubwayError  # noqa: E402
from pathfinding import VALID_MODES  # noqa: E402
from query_service import (  # noqa: E402
    parse_line_preference,
    parse_query_input,
    run_query,
)
from report import (  # noqa: E402
    render_json,
    render_session_text,
    render_text,
    to_dict,
    write_report,
)

EXIT_WORDS = ("quit", "exit", "q")


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation and route planning tool.")
    parser.add_argument("--output_file", default=None,
                        help="write query results to this file")
    parser.add_argument("--format", dest="format", choices=("text", "json"),
                        default="text", help="output format (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of line transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), e.g. 'Line 1' or 'Line 1,Line 2'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser


def _write_session(args, session) -> None:
    """Write all session results to the output file in the chosen format."""
    if args.format == "json":
        content = render_json(session)
    else:
        content = render_session_text(session)
    path = write_report(content, args.output_file)
    print(f"Results saved to {path}")


def main(argv=None) -> int:
    """Run the CLI. Returns a process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must not be negative")

    try:
        data = load_subway_data()
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        passed, messages = run_data_check(data)
        for message in messages:
            print(message)
        return 0 if passed else 1

    try:
        network = build_network(data)
    except (DataLoadError, SubwayError) as exc:
        print(f"Error: failed to build subway network: {exc}", file=sys.stderr)
        return 1

    try:
        parse_line_preference(args.line_preference, network)
    except SubwayError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    print("Beijing Subway Fare Calculator")
    print("Enter a query as 'Starting Station; Ending Station' (or 'quit' to exit).")

    session = []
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
            result = run_query(network, start, end, mode=args.mode,
                               max_transfers=args.max_transfers,
                               line_preference=args.line_preference)
        except SubwayError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: never crash the interactive loop
            print(f"Unexpected error while processing query: {exc}")
            continue

        session.append(result)
        if args.format == "json":
            print(json.dumps(to_dict(result), ensure_ascii=False, indent=2))
        else:
            print(render_text(result))

        if args.output_file:
            try:
                _write_session(args, session)
            except OSError as exc:
                print(f"Error: cannot write output file: {exc}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
