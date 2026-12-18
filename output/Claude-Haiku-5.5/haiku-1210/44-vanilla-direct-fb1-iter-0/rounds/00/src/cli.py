"""Command-line interface for the Beijing Subway fare calculation system.

Supports one-shot options (--check_data, --output_file, --format, --mode,
--max_transfers, --line_preference) and an interactive loop that accepts
'Starting Station; Ending Station' queries until the user quits.
"""

import argparse
import difflib
import sys

import path_report
from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from fare_calculator import FareCalculationError
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig
from route_service import RouteError, RouteService
from subway_network import SubwayDataError, SubwayNetwork, normalize_name

EXIT_WORDS = {"q", "quit", "exit"}
FORMAT_ERROR = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class QueryInputError(Exception):
    """Raised when user input is malformed or refers to unknown stations."""


def _error(message):
    """Print an error message to stderr."""
    print(message, file=sys.stderr)


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI).",
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="write the result of each query to this file (overwritten per query)",
    )
    parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="output format: text or json (default: text)",
    )
    parser.add_argument(
        "--mode",
        choices=list(VALID_MODES),
        default=MODE_SHORTEST_DISTANCE,
        help="path query mode (default: shortest_distance)",
    )
    parser.add_argument(
        "--max_transfers",
        type=int,
        default=None,
        help="maximum number of allowed transfers",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help="preferred line(s), e.g. 'Line 1' or a comma-separated list",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="run the data integrity check and exit",
    )
    return parser


def parse_line_preference(text):
    """Split a comma-separated line preference string into a list of names."""
    if not text:
        return []
    return [part.strip() for part in text.split(",") if part.strip()]


def suggest_stations(network, name):
    """Return a formatted suggestion string for a misspelled station name."""
    matches = difflib.get_close_matches(name, network.station_names(), n=3, cutoff=0.6)
    if not matches:
        return ""
    return " Did you mean: " + ", ".join(matches) + "?"


def parse_query(text, network):
    """Validate a 'Starting Station; Ending Station' query.

    Args:
        text: Raw user input.
        network: The ``SubwayNetwork`` used to verify station names.

    Returns:
        tuple: Official ``(start_name, end_name)``.

    Raises:
        QueryInputError: For format errors, unknown stations or identical stations.
    """
    raw = text.strip()
    if not raw:
        raise QueryInputError("Input is empty, please enter a query in 'Starting Station; Ending Station' format")
    parts = raw.split(";")
    if len(parts) != 2:
        raise QueryInputError(FORMAT_ERROR)
    start_raw = normalize_name(parts[0])
    end_raw = normalize_name(parts[1])
    if not start_raw or not end_raw:
        raise QueryInputError(FORMAT_ERROR)

    start = network.resolve_station(start_raw)
    if start is None:
        raise QueryInputError(
            f"Starting station '{start_raw}' does not exist, please check the station name"
            + suggest_stations(network, start_raw)
        )
    end = network.resolve_station(end_raw)
    if end is None:
        raise QueryInputError(
            f"Ending station '{end_raw}' does not exist, please check the station name"
            + suggest_stations(network, end_raw)
        )
    if start == end:
        raise QueryInputError("Starting station cannot be the same as the ending station")
    return start, end


def handle_query(network, service, text, fmt, output_file):
    """Process one query: validate, compute, print and optionally export.

    Raises:
        QueryInputError, RouteError, FareCalculationError, OSError: On failure.
    """
    start, end = parse_query(text, network)
    try:
        result = service.query(start, end)
    except (RouteError, FareCalculationError):
        raise
    except Exception as exc:
        raise RouteError(f"unexpected failure while computing the path: {exc}") from exc

    content = path_report.format_json(result) if fmt == "json" else path_report.format_text(result)
    print(content)
    if output_file:
        path_report.write_output(content, output_file)
        print(f"Result written to {output_file}")


def run_interactive(network, service, fmt, output_file):
    """Run the continuous query loop until the user quits.

    Returns:
        int: Process exit code (0 on normal exit).
    """
    print("Beijing Subway Fare Calculation System")
    print("Enter a query as 'Starting Station; Ending Station' (or 'q' to quit).")
    while True:
        try:
            raw = input("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if raw.strip().lower() in EXIT_WORDS:
            break
        try:
            handle_query(network, service, raw, fmt, output_file)
        except QueryInputError as exc:
            _error(f"Error: {exc}")
        except FareCalculationError as exc:
            _error(f"Fare calculation error: {exc}")
        except RouteError as exc:
            _error(f"Path calculation error: {exc}")
        except OSError as exc:
            _error(f"Could not write output file: {exc}")
        except Exception as exc:  # last-resort safety net for continuous use
            _error(f"Unexpected error while processing query: {exc}")
    print("Goodbye.")
    return 0


def main(argv=None):
    """Entry point for the CLI.

    Args:
        argv: Optional list of command-line arguments (defaults to sys.argv[1:]).

    Returns:
        int: Process exit code.
    """
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except DataLoadError as exc:
        _error(f"Failed to load subway data: {exc}")
        return 1
    try:
        network = SubwayNetwork(data)
    except SubwayDataError as exc:
        _error(f"Invalid subway data: {exc}")
        return 1

    if args.check_data:
        report = network.check_integrity()
        print(report.format())
        return 0 if report.ok else 1

    preferred = parse_line_preference(args.line_preference)
    for line in preferred:
        if network.resolve_line(line) is None:
            _error(f"Warning: line '{line}' is not a known subway line")

    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except ValueError as exc:
        parser.error(str(exc))
        return 2

    service = RouteService(network, config)
    return run_interactive(network, service, args.format, args.output_file)
