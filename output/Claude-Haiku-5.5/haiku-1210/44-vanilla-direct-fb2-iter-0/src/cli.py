"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import sys

from .data_loader import DATA_FILE_PATH, load_subway_data
from .data_manager import check_data_integrity, format_integrity_report
from .fare_calculator import FareCalculationError
from .input_validator import ValidationError, parse_query, validate_query
from .network import build_network
from .path_report import to_json, to_text
from .pathfinding import (
    MODE_SHORTEST_DISTANCE,
    VALID_MODES,
    NoPathError,
    PathfindingConfig,
)
from .route_service import find_route

PROMPT = "Enter 'Starting Station; Ending Station' (or 'quit' to exit): "
EXIT_WORDS = ("q", "quit", "exit")


def _non_negative_int(value):
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("must be a non-negative integer")
    return number


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Beijing Subway fare calculation system (shortest path and fare query).",
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", dest="output_format", choices=("text", "json"), default="text",
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), comma separated, e.g. \"Line 1\"")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser


def parse_line_preference(value):
    """Split a comma-separated line preference string into a list."""
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def build_config(args, network):
    """Create a PathfindingConfig from parsed CLI arguments."""
    preferred = parse_line_preference(args.line_preference)
    known = set(network.lines())
    for line in preferred:
        if line not in known:
            print(f"Warning: line '{line}' is not in the dataset; preference ignored for it.",
                  file=sys.stderr)
    config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                               preferred_lines=preferred)
    return config.validate()


def _render(result, options, output_format):
    if output_format == "json":
        return to_json(result, options)
    return to_text(result)


def _append_to_file(path, content):
    try:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(content + "\n")
        return True
    except OSError as exc:
        print(f"Error: cannot write output file '{path}': {exc}", file=sys.stderr)
        return False


def run_query_loop(network, config, output_format="text", output_file=None,
                   input_func=input):
    """Run the interactive continuous query loop.

    Returns:
        int: Exit status (0 on normal termination).
    """
    print("Beijing Subway fare query. Type 'Starting Station; Ending Station'.")
    options = {
        "max_transfers": config.max_transfers,
        "line_preference": list(config.preferred_lines),
    }
    while True:
        try:
            raw = input_func(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break

        text = (raw or "").strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break

        try:
            start_raw, end_raw = parse_query(text)
            start, end = validate_query(network, start_raw, end_raw)
        except ValidationError as exc:
            print(f"Error: {exc.message}")
            continue

        try:
            result = find_route(network, start, end, config)
        except NoPathError as exc:
            print(f"Error: no route found between '{start}' and '{end}' ({exc}). "
                  "Check --max_transfers / --line_preference settings.")
            continue
        except FareCalculationError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: keep the session alive
            print(f"Error: path calculation failed: {exc}")
            continue

        output = _render(result, options, output_format)
        print(output)
        if output_file:
            _append_to_file(output_file, output)
    return 0


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional list of command-line arguments (defaults to sys.argv[1:]).

    Returns:
        int: Process exit status.
    """
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
        network = build_network(data)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = check_data_integrity(network)
        print(format_integrity_report(report))
        return 0 if report.ok else 1

    try:
        config = build_config(args, network)
    except ValueError as exc:
        print(f"Error: invalid configuration: {exc}", file=sys.stderr)
        return 2

    return run_query_loop(network, config, args.output_format, args.output_file)
