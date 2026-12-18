"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import sys
from typing import List, Optional, Tuple

from data_loader import DataLoadError
from data_manager import DataError, SubwayNetwork
from pathfinding import VALID_MODES, PathfindingConfig
from route_service import QueryError, compute_route
from visualization import format_json, format_text, write_output

INPUT_FORMAT_HINT = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_WORDS = ("quit", "exit", "q")


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (shortest path and fare query)."
    )
    parser.add_argument(
        "--output_file", default=None, help="Write query results to this file as well as the console."
    )
    parser.add_argument(
        "--format", dest="fmt", choices=["text", "json"], default="text",
        help="Output format: text or json (default: text).",
    )
    parser.add_argument(
        "--mode", choices=list(VALID_MODES), default="shortest_distance",
        help="Path query mode (default: shortest_distance).",
    )
    parser.add_argument(
        "--max_transfers", type=int, default=None, help="Maximum number of allowed transfers."
    )
    parser.add_argument(
        "--line_preference", default=None, help='Preferred line, e.g. "Line 1".'
    )
    parser.add_argument(
        "--check_data", action="store_true", help="Run the data integrity check and exit."
    )
    return parser


def parse_query(text: str) -> Tuple[str, str]:
    """Split a 'Starting Station; Ending Station' query into its two names.

    Raises:
        QueryError: If the input does not follow the required format.
    """
    normalized = text.replace("\uff1b", ";")  # accept full-width semicolon
    parts = normalized.split(";")
    if len(parts) != 2:
        raise QueryError(INPUT_FORMAT_HINT)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise QueryError(INPUT_FORMAT_HINT)
    return start, end


def run_check(network: SubwayNetwork) -> int:
    """Run the data integrity check and print the results.

    Returns:
        0 if no errors were found, 1 otherwise.
    """
    errors, warnings = network.check_integrity()
    print(f"Stations: {len(network.number_to_name)}, connections: {network.graph.num_edges}, "
          f"lines: {len(network.line_names())}")
    if not errors and not warnings:
        print("Data integrity check passed: no issues found.")
    for message in errors:
        print(f"[ERROR] {message}")
    for message in warnings:
        print(f"[WARNING] {message}")
    if errors:
        print(f"Integrity check failed with {len(errors)} error(s).")
        return 1
    print(f"Integrity check finished with {len(warnings)} warning(s).")
    return 0


def run_query(network: SubwayNetwork, text: str, config: PathfindingConfig, fmt: str) -> str:
    """Process one query string and return the rendered output."""
    start, end = parse_query(text)
    result = compute_route(network, start, end, config)
    return format_json(result) if fmt == "json" else format_text(result)


def main(argv: Optional[List[str]] = None) -> int:
    """CLI entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        network = SubwayNetwork()
    except (DataLoadError, DataError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_check(network)

    preferred: List[str] = []
    if args.line_preference:
        canonical = network.standardize_line(args.line_preference)
        if canonical is None:
            print(f"Error: line '{args.line_preference}' does not exist in the network data",
                  file=sys.stderr)
            return 2
        preferred = [canonical]

    config = PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
    )

    print("Beijing Subway fare query. Enter 'Starting Station; Ending Station' "
          "(type 'quit' to exit).")
    session_written = False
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
            output = run_query(network, text, config, args.fmt)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: keep the session alive
            print(f"Error: unexpected failure while calculating the route: {exc}")
            continue

        print(output)
        if args.output_file:
            try:
                write_output(output + "\n", args.output_file, append=session_written)
                session_written = True
            except OSError as exc:
                print(f"Error: cannot write output file '{args.output_file}': {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
