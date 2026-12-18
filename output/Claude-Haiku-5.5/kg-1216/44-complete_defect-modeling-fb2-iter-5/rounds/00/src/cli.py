"""Command-line interface for the Beijing Subway fare calculation system.

Usage examples:
    python src/cli.py
    python src/cli.py --format json --mode comprehensive
    python src/cli.py --max_transfers 2 --line_preference "Line 1" --output_file out/result.txt
    python src/cli.py --check_data
"""

from __future__ import annotations

import argparse
import sys

from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from integrity import IntegrityChecker
from network import SubwayNetwork
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig
from report import FORMAT_JSON, FORMAT_TEXT, build_report, export_report
from route_service import QueryError, find_route

EXIT_COMMANDS = ("quit", "exit", "q")
INPUT_FORMAT_ERROR = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class InputFormatError(ValueError):
    """Raised when a query string does not follow the 'A; B' format."""


def parse_query_input(text):
    """Split a 'Starting Station; Ending Station' query string.

    Returns:
        tuple: (origin, destination) as stripped strings.

    Raises:
        InputFormatError: If the separator count or the station parts are wrong.
    """
    parts = text.split(";")
    if len(parts) != 2:
        raise InputFormatError(INPUT_FORMAT_ERROR)
    origin, destination = parts[0].strip(), parts[1].strip()
    if not origin or not destination:
        raise InputFormatError(INPUT_FORMAT_ERROR)
    return origin, destination


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI)."
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="Export query results to this file.",
    )
    parser.add_argument(
        "--format",
        choices=[FORMAT_TEXT, FORMAT_JSON],
        default=FORMAT_TEXT,
        help="Output format: text or json (default: text).",
    )
    parser.add_argument(
        "--mode",
        choices=list(VALID_MODES),
        default=MODE_SHORTEST_DISTANCE,
        help="Path query mode (default: shortest_distance).",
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
    return parser.parse_args(argv)


def resolve_line_name(text, network):
    """Map a user-supplied line name onto the official line name.

    Raises:
        ValueError: If no such line exists.
    """
    wanted = " ".join(text.split()).casefold()
    for name in network.line_names():
        if name.casefold() == wanted:
            return name
    raise ValueError(
        f"Line preference '{text}' does not exist; available lines: {', '.join(network.line_names())}"
    )


def build_config(args, network):
    """Create a PathfindingConfig from parsed arguments.

    Raises:
        ValueError: If an argument value is invalid.
    """
    if args.max_transfers is not None and args.max_transfers < 0:
        raise ValueError("--max_transfers must be a non-negative integer")
    preferred = []
    if args.line_preference:
        preferred.append(resolve_line_name(args.line_preference, network))
    return PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
    )


def run_query_loop(network, config, fmt, output_file=None):
    """Run the continuous query loop until the user exits.

    Returns:
        int: Process exit code (0 on normal exit).
    """
    written = False
    while True:
        try:
            raw = input("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break

        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break

        try:
            origin_raw, destination_raw = parse_query_input(text)
        except InputFormatError as exc:
            print(f"Error: {exc}")
            continue

        origin = network.standardize_station_name(origin_raw)
        if origin is None:
            print(
                f"Error: Starting station '{origin_raw}' does not exist, please check the station name"
            )
            continue
        destination = network.standardize_station_name(destination_raw)
        if destination is None:
            print(
                f"Error: Ending station '{destination_raw}' does not exist, please check the station name"
            )
            continue
        if origin == destination:
            print("Error: Starting station cannot be the same as the ending station")
            continue

        try:
            result = find_route(network, origin, destination, config)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # Defensive: keep the session alive on unexpected failures.
            print(f"Error: unexpected failure during query: {exc}")
            continue

        report = build_report(result, fmt, output_file)
        print(report.content)
        print()

        if output_file:
            try:
                export_report(report, output_file, append=written)
                written = True
                print(f"Result exported to {output_file}")
            except OSError as exc:
                print(f"Error: cannot write output file: {exc}")
    return 0


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    args = parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
        network = SubwayNetwork(data, DATA_FILE_PATH)
    except (DataLoadError, ValueError, KeyError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        checker = IntegrityChecker()
        passed = checker.run(network)
        print(checker.summary())
        return 0 if passed else 1

    try:
        config = build_config(args, network)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    print("Beijing Subway Fare Calculator")
    preference = ", ".join(config.preferred_lines) if config.preferred_lines else "none"
    transfers = config.max_transfers if config.max_transfers is not None else "unlimited"
    print(f"Mode: {config.mode} | Max transfers: {transfers} | Line preference: {preference}")
    print("Enter a query as 'Starting Station; Ending Station' (type 'quit' to exit).")

    return run_query_loop(network, config, args.format, args.output_file)


if __name__ == "__main__":
    sys.exit(main())
