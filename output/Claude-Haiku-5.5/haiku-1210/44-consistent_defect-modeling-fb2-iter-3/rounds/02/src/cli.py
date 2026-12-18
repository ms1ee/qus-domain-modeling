"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import sys
from typing import List, Optional

from data_loader import DATA_FILE_PATH, load_subway_data
from models import QueryError
from network import SubwayNetwork
from pathfinding import VALID_MODES
from query_service import QueryService
from reporting import build_summary, export_report, render_report

EXIT_WORDS = {"q", "quit", "exit"}
PROMPT = "Enter 'Starting Station; Ending Station' (or 'quit' to exit): "


def _non_negative_int(value: str) -> int:
    """argparse type helper for non-negative integers."""
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid integer value: '{value}'")
    if number < 0:
        raise argparse.ArgumentTypeError("value must be non-negative")
    return number


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation and route query tool."
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="Export the most recent query result to this file.",
    )
    parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="Output format: text (console) or json (structured).",
    )
    parser.add_argument(
        "--mode",
        choices=list(VALID_MODES),
        default="shortest_distance",
        help="Path query mode.",
    )
    parser.add_argument(
        "--max_transfers",
        type=_non_negative_int,
        default=None,
        help="Maximum number of allowed transfers.",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help="Preferred line name, e.g. 'Line 1'.",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="Run the data integrity check and exit.",
    )
    return parser


def run_interactive(service: QueryService, args: argparse.Namespace) -> int:
    """Run the continuous query loop until the user quits."""
    print("Beijing Subway fare calculator. Type 'quit' to exit.")
    while True:
        try:
            text = input(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break

        text = text.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break

        notes: List[str] = []
        try:
            query, notes = service.build_query(
                text, args.mode, args.max_transfers, args.line_preference
            )
            route = service.run_query(query)
            summary = build_summary(route)
            content = render_report(args.format, query, route, summary)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except (ValueError, ArithmeticError, TypeError) as exc:
            print(f"Error: calculation failed: {exc}")
            continue
        except Exception as exc:  # Last-resort guard so the session keeps running.
            print(f"Error: unexpected failure while processing the query: {exc}")
            continue

        for note in notes:
            print(f"Note: {note}")
        print(content)

        if args.output_file:
            try:
                export_report(content, args.output_file)
                print(f"Result exported to {args.output_file}")
            except OSError as exc:
                print(f"Error: could not write output file: {exc}")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    args = build_arg_parser().parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except (OSError, ValueError) as exc:
        print(f"Error: cannot load subway data: {exc}", file=sys.stderr)
        return 1

    network = SubwayNetwork(data)

    if args.check_data:
        issues = network.check_integrity()
        if not issues:
            print("Data integrity check passed: no issues found.")
        else:
            for issue in issues:
                print(issue)
        has_errors = any(issue.startswith("ERROR") for issue in issues)
        return 1 if has_errors else 0

    service = QueryService(network)
    return run_interactive(service, args)
