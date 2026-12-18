"""Command-line interface for the Beijing Subway fare calculator."""
from __future__ import annotations

import argparse
import json
from typing import Optional, Sequence

try:
    from .data_loader import DATA_FILE_PATH, DataLoadError
    from .network import SubwayNetwork
    from .pathfinding import VALID_MODES, PathfindingConfig
    from .route_service import RouteError, RouteService
    from .visualizer import export_to_file, render_json, render_text
except ImportError:  # imported as top-level modules with src/ on sys.path
    from data_loader import DATA_FILE_PATH, DataLoadError
    from network import SubwayNetwork
    from pathfinding import VALID_MODES, PathfindingConfig
    from route_service import RouteError, RouteService
    from visualizer import export_to_file, render_json, render_text

EXIT_COMMANDS = {"quit", "exit", "q"}
INPUT_FORMAT_HINT = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class QueryFormatError(ValueError):
    """Raised when a query string does not follow the 'start; end' format."""


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway shortest-path and fare calculator",
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", dest="output_format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    parser.add_argument("--apply_updates", default=None, metavar="PATH",
                        help="apply data update operations from a JSON file, save and exit")
    return parser.parse_args(argv)


def parse_query(text: str) -> tuple[str, str]:
    """Split a 'Starting Station; Ending Station' string.

    Raises:
        QueryFormatError: If the separator or station names are missing.
    """
    parts = text.split(";")
    if len(parts) != 2:
        raise QueryFormatError(INPUT_FORMAT_HINT)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise QueryFormatError(INPUT_FORMAT_HINT)
    return start, end


def run_check_data(network: SubwayNetwork) -> int:
    """Print the integrity report. Returns the process exit code."""
    issues = network.check_integrity()
    if not issues:
        print("Data integrity check passed: no issues found.")
        return 0
    print(f"Data integrity check found {len(issues)} issue(s):")
    for issue in issues:
        print(f"  - {issue}")
    return 1


def run_updates(network: SubwayNetwork, path: str) -> int:
    """Apply update operations from a JSON file and persist the dataset."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            operations = json.load(fh)
        if not isinstance(operations, list):
            raise ValueError("update file must contain a JSON list of operations")
        messages = network.apply_operations(operations)
        network.save(DATA_FILE_PATH)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(f"Update failed: {exc}")
        return 1
    for message in messages:
        print(message)
    print(f"Updates applied and saved to {DATA_FILE_PATH}")
    return 0


def interactive_loop(service: RouteService, config: PathfindingConfig,
                     output_format: str, output_file: Optional[str]) -> int:
    """Run continuous queries until the user quits. Returns the exit code."""
    print("Enter a query as 'Starting Station; Ending Station' (type 'quit' to exit).")
    while True:
        try:
            raw = input("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            return 0

        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            return 0

        try:
            start, end = parse_query(text)
        except QueryFormatError as exc:
            print(f"Error: {exc}")
            continue

        try:
            result = service.query(start, end, config)
        except RouteError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: never crash the query loop
            print(f"Unexpected error while computing the route: {exc}")
            continue

        try:
            output = render_json(result) if output_format == "json" else render_text(result)
        except Exception as exc:
            print(f"Error while rendering the result: {exc}")
            continue

        print(output)
        if output_file:
            try:
                export_to_file(output, output_file)
                print(f"Result appended to {output_file}")
            except OSError as exc:
                print(f"Could not write output file: {exc}")


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Entry point. Returns the process exit code."""
    args = parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        print("Error: --max_transfers must be a non-negative integer")
        return 2

    try:
        network = SubwayNetwork.from_file()
    except (DataLoadError, ValueError, OSError) as exc:
        print(f"Error: failed to load subway data: {exc}")
        return 1

    if args.check_data:
        return run_check_data(network)
    if args.apply_updates:
        return run_updates(network, args.apply_updates)

    preferred: list[str] = []
    if args.line_preference and args.line_preference.strip():
        preferred = [args.line_preference.strip()]
        if preferred[0] not in network.all_lines():
            print(f"Warning: line '{preferred[0]}' is not in the dataset; the preference has no effect.")

    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except ValueError as exc:
        print(f"Error: {exc}")
        return 2

    service = RouteService(network)
    return interactive_loop(service, config, args.output_format, args.output_file)
