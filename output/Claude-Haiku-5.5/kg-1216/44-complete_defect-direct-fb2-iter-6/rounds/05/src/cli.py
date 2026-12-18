"""Command-line interface for the Beijing Subway fare calculation system.

Supports interactive continuous queries of the form
``Starting Station; Ending Station``, command-line options for output
format, export file, mode, transfer limit and line preference, and the
``--check_data`` integrity check.
"""

import argparse
import sys
from typing import List, Optional, Tuple

from data_loader import DATA_FILE_PATH, load_subway_data
from path_report import QueryError, build_path_summary, format_json, format_text
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, NoPathError, PathfindingConfig
from subway_network import SubwayNetwork

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_COMMANDS = ("quit", "exit", "q")
PROMPT = "Enter query ('Starting Station; Ending Station', or 'quit' to exit): "


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation system (Dijkstra-based route search).",
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="Append query results to this file (JSON results are written one document per line).",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format: 'text' (default) or 'json'.",
    )
    parser.add_argument(
        "--mode",
        choices=VALID_MODES,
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
        help="Preferred line, e.g. 'Line 1'. Several lines may be separated by commas.",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="Run the data integrity check and exit.",
    )
    return parser


def parse_query(text: str) -> Tuple[str, str]:
    """Split a 'Starting Station; Ending Station' query into its two parts.

    Raises:
        ValueError: If the input does not contain exactly one semicolon
            separating two non-empty station names.
    """
    parts = text.split(";")
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise ValueError(INPUT_FORMAT_MESSAGE)
    return parts[0].strip(), parts[1].strip()


def resolve_stations(network: SubwayNetwork, text: str) -> Tuple[str, str]:
    """Validate a query and return the official names of both stations.

    Raises:
        ValueError: With a user-facing message for format, existence or
            logical errors.
    """
    start_raw, end_raw = parse_query(text)
    start = network.standardize_station_name(start_raw)
    if start is None:
        raise ValueError(
            f"Starting station '{start_raw}' does not exist, please check the station name"
        )
    end = network.standardize_station_name(end_raw)
    if end is None:
        raise ValueError(
            f"Ending station '{end_raw}' does not exist, please check the station name"
        )
    if start == end:
        raise ValueError("Starting station cannot be the same as the ending station")
    return start, end


def build_config(args: argparse.Namespace, network: SubwayNetwork) -> PathfindingConfig:
    """Create a PathfindingConfig from parsed command-line arguments.

    Raises:
        ValueError: If the transfer limit is invalid.
    """
    preferred: List[str] = []
    if args.line_preference:
        preferred = [item.strip() for item in args.line_preference.split(",") if item.strip()]
        known = set(network.lines())
        for line in preferred:
            if line not in known:
                print(f"Warning: line preference '{line}' is not a known line", file=sys.stderr)
    return PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
    )


def answer_query(
    network: SubwayNetwork,
    text: str,
    config: PathfindingConfig,
    output_format: str,
) -> str:
    """Process one query string and return the rendered result.

    Raises:
        ValueError, NoPathError, QueryError: For user or calculation errors.
    """
    start, end = resolve_stations(network, text)
    summary = build_path_summary(network, start, end, config)
    if output_format == "json":
        return format_json(summary)
    return format_text(summary)


def write_output_file(path: str, content: str) -> None:
    """Append rendered content to the output file."""
    try:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(content + "\n")
    except OSError as exc:
        print(f"Error: could not write output file '{path}': {exc}")


def run_check(network: SubwayNetwork) -> int:
    """Print the data integrity report and return the process exit code."""
    issues = network.check_integrity()
    if not issues:
        print("Data integrity check passed: no issues found.")
        return 0
    print(f"Data integrity check found {len(issues)} issue(s):")
    for issue in issues:
        print(f"  {issue}")
    has_errors = any(issue.startswith("ERROR") for issue in issues)
    return 1 if has_errors else 0


def run_interactive(
    network: SubwayNetwork,
    config: PathfindingConfig,
    output_format: str,
    output_file: Optional[str],
) -> None:
    """Run the continuous query loop until the user quits or input ends."""
    print("Beijing Subway Fare Calculation System")
    print("Enter 'Starting Station; Ending Station' to query. Type 'quit' to exit.")
    while True:
        try:
            raw = input(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break

        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break

        try:
            rendered = answer_query(network, text, config, output_format)
        except (ValueError, NoPathError, QueryError) as exc:
            print(str(exc))
            continue
        except Exception as exc:  # defensive catch-all keeps the session alive
            print(f"Unexpected error while processing query: {exc}")
            continue

        print(rendered)
        if output_file:
            write_output_file(output_file, rendered)


def main(argv: Optional[List[str]] = None) -> int:
    """Entry point for the CLI.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
        network = SubwayNetwork(data)
    except (OSError, ValueError) as exc:
        print(f"Error: failed to load subway data from '{DATA_FILE_PATH}': {exc}")
        return 1

    if args.check_data:
        return run_check(network)

    try:
        config = build_config(args, network)
    except ValueError as exc:
        print(f"Error: {exc}")
        return 2

    run_interactive(network, config, args.format, args.output_file)
    return 0
