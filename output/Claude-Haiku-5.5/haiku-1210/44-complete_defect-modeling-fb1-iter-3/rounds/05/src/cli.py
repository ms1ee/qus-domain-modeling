"""Command-line interface for the Beijing Subway fare calculator.

Supported arguments:
    --output_file     append query results to a file
    --format          text | json
    --mode            shortest_distance | least_transfer | comprehensive
    --max_transfers   maximum number of transfers
    --line_preference preferred line(s), comma separated (e.g. "Line 1")
    --check_data      run the data integrity check and exit
    --data_file       optional path of an alternative dataset file
"""

from __future__ import annotations

import argparse
import sys
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from data_integrity import check_integrity, format_report
from data_loader import DATA_FILE_PATH, load_subway_data
from pathfinding import (
    VALID_MODES,
    MODE_SHORTEST_DISTANCE,
    NoPathError,
    PathfindingConfig,
    ShortestPath,
)
from report import append_report, build_summary, format_summary
from subway_network import SubwayNetwork

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2

QUIT_WORDS = ("q", "quit", "exit")
INPUT_PROMPT = "Enter query as 'Starting Station; Ending Station' (or 'quit' to exit): "


class QueryError(Exception):
    """A user-facing error in a query (format, unknown station, path, fare)."""


def _non_negative_int(value: str) -> int:
    """argparse type: a non-negative integer."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"'{value}' is not an integer") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("the value must be non-negative")
    return number


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="beijing_subway_fare",
        description="Beijing Subway route and fare calculator.",
    )
    parser.add_argument(
        "--output_file", default=None,
        help="append query results to this file",
    )
    parser.add_argument(
        "--format", dest="fmt", choices=["text", "json"], default="text",
        help="output format (default: text)",
    )
    parser.add_argument(
        "--mode", choices=list(VALID_MODES), default=MODE_SHORTEST_DISTANCE,
        help="path query mode (default: shortest_distance)",
    )
    parser.add_argument(
        "--max_transfers", type=_non_negative_int, default=None,
        help="maximum number of transfers allowed",
    )
    parser.add_argument(
        "--line_preference", default=None,
        help="preferred line(s), comma separated, e.g. 'Line 1'",
    )
    parser.add_argument(
        "--check_data", action="store_true",
        help="run the data integrity check and exit",
    )
    parser.add_argument(
        "--data_file", default=DATA_FILE_PATH,
        help="path of the subway dataset JSON file",
    )
    return parser


def parse_query(text: str) -> Tuple[str, str]:
    """Split a 'Starting Station; Ending Station' string.

    Raises:
        QueryError: If the format is wrong.
    """
    parts = text.split(";")
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise QueryError(
            "Input format incorrect, please use 'Starting Station; Ending Station' format"
        )
    return parts[0].strip(), parts[1].strip()


def validate_query(network: SubwayNetwork, start_input: str, end_input: str) -> Tuple[str, str]:
    """Standardize station names and apply logical validation.

    Returns:
        The official (start, end) station names.

    Raises:
        QueryError: If a station does not exist or both stations are equal.
    """
    start = network.resolve_station(start_input)
    if start is None:
        raise QueryError(
            f"Starting station '{start_input}' does not exist, please check the station name"
        )
    end = network.resolve_station(end_input)
    if end is None:
        raise QueryError(
            f"Ending station '{end_input}' does not exist, please check the station name"
        )
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")
    return start, end


def parse_line_preferences(network: SubwayNetwork, raw: Optional[str]) -> List[str]:
    """Parse and standardize the comma-separated line preference argument.

    Raises:
        QueryError: If a line name is unknown.
    """
    if not raw:
        return []
    result: List[str] = []
    for item in raw.split(","):
        if not item.strip():
            continue
        line = network.resolve_line(item)
        if line is None:
            raise QueryError(f"Line '{item.strip()}' does not exist in the dataset")
        if line not in result:
            result.append(line)
    return result


def compute_route(
    network: SubwayNetwork,
    start: str,
    end: str,
    config: PathfindingConfig,
) -> Dict:
    """Compute the route and its summary between two official station names.

    Raises:
        QueryError: If the path or fare calculation fails.
    """
    source = network.station_number(start)
    target = network.station_number(end)
    try:
        finder = ShortestPath(network.graph, source, config)
        numbers, edges = finder.path_with_edges(target)
    except NoPathError as exc:
        raise QueryError(f"Path calculation failed: {exc}") from exc
    except ValueError as exc:
        raise QueryError(f"Path calculation failed: {exc}") from exc

    names = [network.station_name(n) for n in numbers]
    try:
        return build_summary(
            start,
            end,
            config,
            names,
            edges,
            network.graph.station_lines,
        )
    except (TypeError, ValueError) as exc:
        raise QueryError(f"Fare calculation failed: {exc}") from exc


def run_session(
    network: SubwayNetwork,
    config: PathfindingConfig,
    fmt: str,
    output_file: Optional[str],
    read: Callable[[str], str] = input,
    write: Callable[[str], None] = print,
) -> int:
    """Run the interactive continuous query loop.

    Returns:
        EXIT_OK when the user quits or input ends.
    """
    write("Beijing Subway fare calculator. Enter 'Starting Station; Ending Station' "
          "to query, or 'quit' to exit.")
    while True:
        try:
            raw = read(INPUT_PROMPT)
        except (EOFError, KeyboardInterrupt):
            write("")
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in QUIT_WORDS:
            break
        try:
            start_input, end_input = parse_query(text)
            start, end = validate_query(network, start_input, end_input)
            summary = compute_route(network, start, end, config)
        except QueryError as exc:
            write(f"Error: {exc}")
            continue
        except Exception as exc:  # last-resort guard so the session keeps running
            write(f"Unexpected error while processing the query: {exc}")
            continue

        write(format_summary(summary, fmt))
        if output_file:
            try:
                append_report(output_file, summary, fmt)
            except OSError as exc:
                write(f"Error: cannot write output file '{output_file}': {exc}")
            else:
                write(f"Result appended to {output_file}")
    return EXIT_OK


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Program entry point.

    Returns:
        Process exit code.
    """
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        data = load_subway_data(args.data_file)
    except (OSError, ValueError) as exc:
        print(f"Error: cannot load subway data: {exc}", file=sys.stderr)
        return EXIT_ERROR

    try:
        network = SubwayNetwork(data)
    except (KeyError, TypeError, ValueError) as exc:
        print(f"Error: invalid subway data: {exc!r}", file=sys.stderr)
        return EXIT_ERROR

    if args.check_data:
        report = check_integrity(network)
        print(format_report(report))
        return EXIT_OK if report.ok else EXIT_ERROR

    try:
        preferred = parse_line_preferences(network, args.line_preference)
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except (QueryError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return EXIT_USAGE

    return run_session(network, config, args.fmt, args.output_file)
