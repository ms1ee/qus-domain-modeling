"""Command-line interface for the Beijing Subway fare calculator."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Callable, List, Optional

try:  # when imported as part of the ``src`` package
    from .data_loader import load_network, load_subway_data
    from .data_manager import check_integrity
    from .models import SubwayNetwork
    from .path_report import (QueryResult, make_result, render_json,
                              render_text, to_dict)
    from .pathfinding import (MODES, PathNotFoundError, PathfindingConfig,
                              plan_route)
    from .query_parser import (InputFormatError, LogicalQueryError,
                               StationNotFoundError, parse_query,
                               standardize_station_name, validate_logic)
except ImportError:  # when the src/ directory itself is on sys.path
    from data_loader import load_network, load_subway_data
    from data_manager import check_integrity
    from models import SubwayNetwork
    from path_report import (QueryResult, make_result, render_json,
                             render_text, to_dict)
    from pathfinding import (MODES, PathNotFoundError, PathfindingConfig,
                             plan_route)
    from query_parser import (InputFormatError, LogicalQueryError,
                              StationNotFoundError, parse_query,
                              standardize_station_name, validate_logic)

EXIT_WORDS = {"q", "quit", "exit"}
SEPARATOR = "-" * 60


class PathCalculationError(RuntimeError):
    """Unexpected failure while computing a route."""


class FareCalculationError(RuntimeError):
    """Unexpected failure while computing the fare or summary."""


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="beijing_subway_fare",
        description="Beijing Subway shortest path and fare calculator.",
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="output format (file export uses JSON Lines for json)")
    parser.add_argument("--mode", choices=MODES, default="shortest_distance",
                        help="path query mode")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help='preferred line, e.g. "Line 1"')
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser


def execute_query(network: SubwayNetwork, text: str,
                  config: PathfindingConfig) -> QueryResult:
    """Parse, validate and answer one query.

    Raises:
        InputFormatError, StationNotFoundError, LogicalQueryError: input issues.
        PathNotFoundError: no route satisfies the constraints.
        PathCalculationError: unexpected path computation failure.
        FareCalculationError: unexpected fare/summary failure.
    """
    raw_start, raw_end = parse_query(text)
    start = standardize_station_name(network, raw_start, "Starting")
    end = standardize_station_name(network, raw_end, "Ending")
    validate_logic(start, end)

    try:
        route = plan_route(network, start, end, config)
    except PathNotFoundError:
        raise
    except Exception as exc:
        raise PathCalculationError(f"path calculation failed: {exc}") from exc

    try:
        return make_result(route, config)
    except Exception as exc:
        raise FareCalculationError(f"fare calculation failed: {exc}") from exc


def _append_to_file(path: str, result: QueryResult, fmt: str) -> None:
    """Append one query result to the output file."""
    with open(path, "a", encoding="utf-8") as handle:
        if fmt == "json":
            handle.write(json.dumps(to_dict(result), ensure_ascii=False) + "\n")
        else:
            handle.write(render_text(result) + "\n\n")


def run_query_loop(network: SubwayNetwork, config: PathfindingConfig, fmt: str,
                   output_file: Optional[str],
                   input_fn: Callable[[str], str] = input) -> int:
    """Run the continuous query loop until the user quits.

    Returns:
        Process exit code (0 on normal termination).
    """
    print("Beijing Subway Fare Calculator")
    print("Enter 'Starting Station; Ending Station' (or 'quit' to exit).")
    while True:
        try:
            text = input_fn("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break

        stripped = text.strip()
        if not stripped:
            continue
        if stripped.lower() in EXIT_WORDS:
            break

        try:
            result = execute_query(network, stripped, config)
        except (InputFormatError, StationNotFoundError, LogicalQueryError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            continue
        except PathNotFoundError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            continue
        except PathCalculationError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            continue
        except FareCalculationError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            continue

        if fmt == "json":
            print(render_json(result))
        else:
            print(render_text(result))

        if output_file:
            try:
                _append_to_file(output_file, result, fmt)
            except OSError as exc:
                print(f"Error: could not write output file: {exc}", file=sys.stderr)
    return 0


def run_data_check() -> int:
    """Execute the data integrity check and return an exit code."""
    try:
        data = load_subway_data()
    except (OSError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1
    report = check_integrity(data)
    print(report.render())
    return 0 if report.ok else 1


def main(argv: Optional[List[str]] = None) -> int:
    """CLI entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.check_data:
        return run_data_check()

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be non-negative")

    try:
        network = load_network()
    except (OSError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    preferred: List[str] = []
    if args.line_preference and args.line_preference.strip():
        preferred = [args.line_preference.strip()]
        if preferred[0] not in network.line_names():
            print(f"Warning: line '{preferred[0]}' is not in the network; "
                  f"the preference will have no effect.", file=sys.stderr)

    try:
        config = PathfindingConfig(mode=args.mode,
                                   max_transfers=args.max_transfers,
                                   preferred_lines=preferred)
    except ValueError as exc:
        parser.error(str(exc))
        return 2

    return run_query_loop(network, config, args.format, args.output_file)
