"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse

from data_checker import DataIntegrityChecker
from data_loader import DATA_FILE_PATH
from network import SubwayNetwork
from pathfinding import MODE_COMPREHENSIVE, VALID_MODES
from query_service import (
    FareCalculationError,
    InputFormatError,
    PathCalculationError,
    parse_query_input,
    run_query,
)
from report import render_report

OUTPUT_FORMATS = ("text", "json")
EXIT_WORDS = {"quit", "exit", "q"}
QUERY_PROMPT = "Enter 'Starting Station; Ending Station' (or 'quit' to exit): "


def build_parser():
    """Create the argument parser for the CLI."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (Dijkstra based)."
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="Append each query result to this file (JSON results are separated by blank lines).",
    )
    parser.add_argument(
        "--format",
        choices=OUTPUT_FORMATS,
        default="text",
        help="Output format: text or json (default: text).",
    )
    parser.add_argument(
        "--mode",
        choices=VALID_MODES,
        default=MODE_COMPREHENSIVE,
        help="Path query mode (default: comprehensive).",
    )
    parser.add_argument(
        "--max_transfers",
        type=int,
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


def run_check_data(network):
    """Run the data integrity check, print the report and return an exit code."""
    checker = DataIntegrityChecker(network)
    checker.run()
    print(checker.format_report())
    return 1 if checker.has_errors() else 0


def emit(content, args):
    """Print the rendered result and optionally append it to the output file."""
    print(content)
    if args.output_file:
        try:
            with open(args.output_file, "a", encoding="utf-8") as handle:
                handle.write(content + "\n\n")
            print(f"Result saved to {args.output_file}")
        except OSError as exc:
            print(f"Error: could not write output file: {exc}")


def handle_query(text, network, args):
    """Process one query line. Returns True on success, False on any reported error."""
    try:
        origin_raw, destination_raw = parse_query_input(text)
    except InputFormatError:
        print("Input format incorrect, please use 'Starting Station; Ending Station' format")
        return False

    try:
        result = run_query(
            network,
            origin_raw,
            destination_raw,
            mode=args.mode,
            max_transfers=args.max_transfers,
            line_preference=args.line_preference,
        )
    except ValueError as exc:
        print(f"Error: {exc}")
        return False
    except PathCalculationError as exc:
        print(f"Path calculation error: {exc}")
        return False
    except FareCalculationError as exc:
        print(f"Fare calculation error: {exc}")
        return False

    try:
        content = render_report(result, args.format)
    except Exception as exc:  # noqa: BLE001
        print(f"Report generation error: {exc}")
        return False

    emit(content, args)
    return True


def main(argv=None):
    """Entry point of the CLI. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        network = SubwayNetwork.from_file(DATA_FILE_PATH)
    except (OSError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}")
        return 1

    if args.check_data:
        return run_check_data(network)

    if args.line_preference and args.line_preference not in network.lines:
        print(f"Warning: line '{args.line_preference}' is not a known line; preference has no effect")

    print(
        f"Beijing Subway Fare Calculator - {len(network.station_to_number)} stations, "
        f"{len(network.data['connections'])} connections loaded."
    )

    while True:
        try:
            line = input(QUERY_PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.lower() in EXIT_WORDS:
            break
        handle_query(stripped, network, args)

    return 0
