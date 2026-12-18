"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import sys
from typing import Callable, List, Optional, Sequence

from data_loader import DATA_FILE_PATH, load_subway_data
from integrity_checker import check_data
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig
from report import render_result
from route_service import INPUT_FORMAT_MESSAGE, RouteQueryError, RouteService
from subway_network import SubwayNetwork

FORMAT_CHOICES = ("text", "json")
EXIT_WORDS = {"q", "quit", "exit"}


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (interactive CLI).")
    parser.add_argument("--output_file", default=None,
                        help="Append query results to this file.")
    parser.add_argument("--format", dest="format", choices=FORMAT_CHOICES, default="text",
                        help="Output format: text or json (default: text).")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="Path query mode (default: shortest_distance).")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of allowed transfers.")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line(s), e.g. 'Line 1' or comma separated list.")
    parser.add_argument("--check_data", action="store_true",
                        help="Run the data integrity check and exit.")
    return parser


def parse_line_preference(text: Optional[str]) -> List[str]:
    """Split a comma separated line preference string into line names."""
    if not text:
        return []
    return [part.strip() for part in text.split(",") if part.strip()]


def write_output(path: str, content: str) -> None:
    """Append rendered content to the output file."""
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(content + "\n\n")


def run_query_loop(service: RouteService, config: PathfindingConfig,
                   output_format: str, output_file: Optional[str],
                   input_func: Callable[[str], str] = input) -> int:
    """Run the continuous query cycle until the user quits.

    Returns:
        Process exit code (0 on normal termination).
    """
    print("Beijing Subway fare calculator")
    print(INPUT_FORMAT_MESSAGE)
    print("Type 'q' to quit.")

    while True:
        try:
            text = input_func("Enter query: ")
        except (EOFError, KeyboardInterrupt):
            print()
            break

        stripped = text.strip()
        if stripped.lower() in EXIT_WORDS:
            break
        if not stripped:
            continue

        try:
            start, end = RouteService.parse_query(stripped)
            result = service.query(start, end, config)
            rendered = render_result(result, output_format)
        except RouteQueryError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # last-resort guard so the session keeps running
            print(f"Unexpected error while processing query: {exc}")
            continue

        print(rendered)
        if output_file:
            try:
                write_output(output_file, rendered)
            except OSError as exc:
                print(f"Error: could not write output file '{output_file}': {exc}")
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except (OSError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = check_data(data)
        print(report.render())
        return 0 if report.ok else 1

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be non-negative")

    try:
        network = SubwayNetwork(data)
    except ValueError as exc:
        print(f"Error: invalid subway data: {exc}", file=sys.stderr)
        return 1

    preferred = parse_line_preference(args.line_preference)
    known_lines = set(network.lines())
    for line in preferred:
        if line not in known_lines:
            print(f"Warning: line '{line}' is not present in the dataset", file=sys.stderr)

    try:
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                                   preferred_lines=preferred)
    except ValueError as exc:
        parser.error(str(exc))

    service = RouteService(network)
    return run_query_loop(service, config, args.format, args.output_file)
