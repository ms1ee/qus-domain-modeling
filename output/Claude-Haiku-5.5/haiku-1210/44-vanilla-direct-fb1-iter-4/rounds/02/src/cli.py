"""Command-line interface for the Beijing Subway fare calculation system.

Supports:
    * interactive continuous queries in the form "Starting Station; Ending Station";
    * command-line options (--output_file, --format, --mode, --max_transfers,
      --line_preference, --check_data);
    * layered error handling for input, station, path and fare problems.
"""

from __future__ import annotations

import argparse
from typing import Callable, List, Optional, Sequence, Tuple

from data_loader import DATA_FILE_PATH, load_subway_data
from network import SubwayNetwork
from pathfinding import MODE_SHORTEST_DISTANCE, MODES, PathfindingConfig
from reporter import append_report, render_report
from service import RouteError, plan_route

EXIT_COMMANDS = ("q", "quit", "exit")
INPUT_FORMAT_MESSAGE = (
    "Input format incorrect, please use 'Starting Station; Ending Station' format"
)


class QueryInputError(Exception):
    """Raised for malformed or invalid user queries."""


def parse_arguments(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation and route planning tool."
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="Append query results to this file.",
    )
    parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="Output format (default: text).",
    )
    parser.add_argument(
        "--mode",
        choices=list(MODES),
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
        help="Preferred line(s), e.g. 'Line 1'. Separate several with commas.",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="Run the data integrity check and exit.",
    )
    return parser.parse_args(argv)


def build_config(args: argparse.Namespace) -> PathfindingConfig:
    """Create a PathfindingConfig from parsed command-line arguments."""
    preferred: List[str] = []
    if args.line_preference:
        preferred = [part.strip() for part in args.line_preference.split(",") if part.strip()]
    return PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
    )


def parse_query(text: str) -> Tuple[str, str]:
    """Split a 'Starting Station; Ending Station' query into its two parts.

    Raises:
        QueryInputError: If the format is not exactly two non-empty parts
            separated by a semicolon.
    """
    parts = text.split(";")
    if len(parts) != 2:
        raise QueryInputError(INPUT_FORMAT_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise QueryInputError(INPUT_FORMAT_MESSAGE)
    return start, end


def resolve_station(network: SubwayNetwork, raw: str, role: str) -> str:
    """Standardise a station name and verify that it exists.

    Args:
        network: The subway network.
        raw: The user-entered station name.
        role: "Starting" or "Ending", used in error messages.

    Raises:
        QueryInputError: If the station does not exist.
    """
    name = network.find_station(raw)
    if name is None:
        message = (
            f"{role} station '{raw}' does not exist, please check the station name"
        )
        suggestions = network.suggest_stations(raw)
        if suggestions:
            message += f". Did you mean: {', '.join(suggestions)}?"
        raise QueryInputError(message)
    return name


def run_query(
    network: SubwayNetwork,
    query_text: str,
    config: PathfindingConfig,
    fmt: str,
    output_file: Optional[str] = None,
    printer: Callable[[str], None] = print,
) -> str:
    """Execute one query end-to-end: validate, plan, render, print and export.

    Returns:
        The rendered report.
    """
    start_raw, end_raw = parse_query(query_text)
    start = resolve_station(network, start_raw, "Starting")
    end = resolve_station(network, end_raw, "Ending")
    if start == end:
        raise QueryInputError("Starting station cannot be the same as the ending station")

    result = plan_route(network, start, end, config)
    report = render_report(result, fmt)
    printer(report)
    if output_file:
        append_report(output_file, report)
    return report


def interactive_loop(
    network: SubwayNetwork,
    config: PathfindingConfig,
    fmt: str,
    output_file: Optional[str],
    input_func: Callable[[str], str] = input,
    printer: Callable[[str], None] = print,
) -> int:
    """Run the continuous query loop until the user quits."""
    printer(
        "Beijing Subway fare calculator. Enter 'Starting Station; Ending Station' "
        "to query, or 'q' to quit."
    )
    while True:
        try:
            raw = input_func("> ")
        except (EOFError, KeyboardInterrupt):
            printer("")
            break

        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break

        try:
            run_query(network, text, config, fmt, output_file, printer)
        except QueryInputError as exc:
            printer(f"Error: {exc}")
        except RouteError as exc:
            printer(f"Path error: {exc}")
        except OSError as exc:
            printer(f"File output error: {exc}")
        except Exception as exc:  # Path or fare calculation failures.
            printer(f"Unexpected error while processing query: {exc}")
    return 0


def run_integrity_check(network: SubwayNetwork, printer: Callable[[str], None] = print) -> int:
    """Print network statistics and integrity problems.

    Returns:
        0 if the data passes all checks, 1 otherwise.
    """
    stats = network.statistics()
    printer("Network statistics:")
    printer(f"  Stations: {stats['stations']}")
    printer(f"  Connections: {stats['connections']}")
    printer(f"  Lines: {stats['lines']}")
    printer(f"  Transfer stations: {stats['transfer_stations']}")

    problems = network.check_integrity()
    if not problems:
        printer("Data integrity check passed.")
        return 0
    printer(f"Data integrity check found {len(problems)} problem(s):")
    for problem in problems:
        printer(f"  - {problem}")
    return 1


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    args = parse_arguments(argv)

    try:
        network = SubwayNetwork(load_subway_data(DATA_FILE_PATH))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Failed to load subway data from '{DATA_FILE_PATH}': {exc}")
        return 1

    if args.check_data:
        return run_integrity_check(network)

    try:
        config = build_config(args)
    except ValueError as exc:
        print(f"Invalid argument: {exc}")
        return 2

    return interactive_loop(network, config, args.format, args.output_file)
