"""Command-line interface for the Beijing Subway fare calculator."""

import argparse
import re

from errors import (
    FareError,
    InputFormatError,
    LogicError,
    NoPathError,
    StationNotFoundError,
    SubwayError,
)
from integrity import run_check
from network import SubwayNetwork
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig
from query_service import parse_query, run_query
from report import FORMAT_JSON, FORMAT_TEXT, export_to_file, render

EXIT_WORDS = {"q", "quit", "exit"}
INPUT_PROMPT = "Enter 'Starting Station; Ending Station' (or 'q' to quit): "
INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


def build_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="beijing_subway_fare",
        description="Beijing Subway fare calculation system (CLI).",
    )
    parser.add_argument(
        "--output_file", default=None,
        help="append query results to this file",
    )
    parser.add_argument(
        "--format", choices=[FORMAT_TEXT, FORMAT_JSON], default=FORMAT_TEXT,
        help="output format: text or json (default: text)",
    )
    parser.add_argument(
        "--mode", choices=list(VALID_MODES), default=MODE_SHORTEST_DISTANCE,
        help="path query mode (default: shortest_distance)",
    )
    parser.add_argument(
        "--max_transfers", type=int, default=None,
        help="maximum number of allowed transfers",
    )
    parser.add_argument(
        "--line_preference", default=None,
        help="preferred line name(s), e.g. 'Line 1' (comma separated for several)",
    )
    parser.add_argument(
        "--check_data", action="store_true",
        help="run the data integrity check and exit",
    )
    return parser


def parse_line_preference(value, known_lines):
    """Parse the ``--line_preference`` value.

    Returns:
        tuple: ``(resolved_lines, unknown_lines)``. Known line names are
        matched case-insensitively and replaced by their canonical spelling.
    """
    if not value:
        return [], []
    requested = [item.strip() for item in re.split(r"[,;，；]", value) if item.strip()]
    lookup = {line.lower(): line for line in known_lines}
    resolved = []
    unknown = []
    for item in requested:
        canonical = lookup.get(item.lower())
        if canonical is None:
            unknown.append(item)
            name = item
        else:
            name = canonical
        if name not in resolved:
            resolved.append(name)
    return resolved, unknown


def process_query(network, text, config, fmt, output_file=None):
    """Handle one user query: compute, print and optionally export the result.

    Returns:
        bool: True if the query succeeded.
    """
    try:
        start_query, end_query = parse_query(text)
        result = run_query(network, start_query, end_query, config)
    except InputFormatError:
        print(INPUT_FORMAT_MESSAGE)
        return False
    except StationNotFoundError as exc:
        print(str(exc))
        return False
    except LogicError as exc:
        print(f"Error: {exc}")
        return False
    except NoPathError as exc:
        print(f"No route found: {exc}")
        return False
    except FareError as exc:
        print(f"Fare calculation error: {exc}")
        return False
    except SubwayError as exc:
        print(f"Error: {exc}")
        return False
    except Exception as exc:  # last-resort guard so the session keeps running
        print(f"Unexpected error while processing query: {exc}")
        return False

    content = render(result, fmt)
    print(content)

    if output_file:
        try:
            export_to_file(output_file, content)
            print(f"Result appended to {output_file}")
        except OSError as exc:
            print(f"Warning: could not write output file '{output_file}': {exc}")
    return True


def run_interactive(network, config, fmt, output_file=None, input_func=input):
    """Run the continuous query loop until the user quits or input ends.

    Returns:
        int: Process exit code (0 on normal termination).
    """
    print("Beijing Subway fare calculator. Type 'q' to quit.")
    while True:
        try:
            text = input_func(INPUT_PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        stripped = (text or "").strip()
        if stripped.lower() in EXIT_WORDS:
            break
        if not stripped:
            continue
        process_query(network, stripped, config, fmt, output_file)
    print("Goodbye.")
    return 0


def main(argv=None):
    """CLI entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        print("Error: --max_transfers must not be negative")
        return 2

    try:
        network = SubwayNetwork.from_file()
    except SubwayError as exc:
        print(f"Error: failed to load subway data: {exc}")
        return 1
    except OSError as exc:
        print(f"Error: failed to read subway data: {exc}")
        return 1

    if args.check_data:
        ok, text = run_check(network)
        print(text)
        return 0 if ok else 1

    preferred, unknown = parse_line_preference(args.line_preference, network.line_names())
    for item in unknown:
        print(f"Warning: line '{item}' is not a known line; preference may have no effect")

    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except ValueError as exc:
        print(f"Error: {exc}")
        return 2

    return run_interactive(network, config, args.format, args.output_file)
