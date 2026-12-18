"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import json
import re
import sys

from data_loader import DataLoadError, load_subway_data
from data_manager import DataManager
from path_report import PathSummary, build_summary
from pathfinding import MODES, PathfindingConfig, ShortestPath
from subway_network import SubwayNetwork

# Accepted separators between starting and ending station (ASCII and full-width).
SEPARATOR_PATTERN = re.compile(r"[;\uff1b,\uff0c]")
QUIT_COMMANDS = ("q", "quit", "exit")


class CLIError(Exception):
    """Base class for user-facing errors in the CLI."""


class InputFormatError(CLIError):
    """The query text does not follow the 'Starting Station; Ending Station' format."""


class StationNotFoundError(CLIError):
    """A station name does not exist in the network."""


class QueryLogicError(CLIError):
    """The query is logically invalid (e.g., identical start and end)."""


class PathCalculationError(CLIError):
    """A route could not be computed."""


class FareCalculationError(CLIError):
    """The fare or summary could not be computed."""


def parse_non_negative_int(value):
    """argparse type: parse a non-negative integer."""
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError(f"invalid integer value: {value!r}")
    if number < 0:
        raise argparse.ArgumentTypeError("value must be zero or positive")
    return number


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculator: shortest path, transfers and fares.",
    )
    parser.add_argument("--output_file", default=None,
                        help="write query results to this file")
    parser.add_argument("--format", dest="output_format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(MODES), default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=parse_non_negative_int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def parse_args(argv=None):
    """Parse command-line arguments."""
    return build_arg_parser().parse_args(argv)


def split_query(text):
    """Split 'Starting Station; Ending Station' into two non-empty names.

    Raises:
        InputFormatError: if the text does not contain exactly two parts.
    """
    parts = [part.strip() for part in SEPARATOR_PATTERN.split(text)]
    if len(parts) != 2 or not all(parts):
        raise InputFormatError(
            "Input format incorrect, please use 'Starting Station; Ending Station' format"
        )
    return parts[0], parts[1]


def resolve_station(network, raw, role):
    """Standardize a station name; raise StationNotFoundError if unknown."""
    name = network.resolve_station(raw)
    if name is None:
        raise StationNotFoundError(
            f"{role} station '{raw}' does not exist, please check the station name"
        )
    return name


def run_query(network, start, end, mode, max_transfers=None, preferred_lines=None):
    """Compute the route between two official station names and summarize it.

    Returns:
        PathSummary for the route.

    Raises:
        QueryLogicError, PathCalculationError, FareCalculationError.
    """
    if start == end:
        raise QueryLogicError("Starting station cannot be the same as the ending station")

    try:
        config = PathfindingConfig(mode=mode, max_transfers=max_transfers,
                                   preferred_lines=preferred_lines or [])
        source = network.number_of(start)
        target = network.number_of(end)
        finder = ShortestPath(network.graph, source, config)
        if not finder.has_path_to(target):
            hint = f" within {max_transfers} transfer(s)" if max_transfers is not None else ""
            raise PathCalculationError(f"No route found from '{start}' to '{end}'{hint}")
        numbers, edges = finder.path_with_edges(target)
    except PathCalculationError:
        raise
    except Exception as exc:  # defensive: unexpected algorithm failure
        raise PathCalculationError(f"Path calculation failed: {exc}") from exc

    names = [network.name_of(number) for number in numbers]
    try:
        return build_summary(start, end, mode, names, edges)
    except Exception as exc:  # defensive: fare or summary failure
        raise FareCalculationError(f"Fare calculation failed: {exc}") from exc


def render_summary(summary, output_format, extra_query=None):
    """Render a summary as text or JSON."""
    if output_format == "json":
        return json.dumps(summary.to_dict(extra_query), ensure_ascii=False, indent=2)
    return summary.to_text()


def write_output(text, path, overwrite):
    """Write text to a file (overwrite, or append for later queries).

    Raises:
        CLIError: if the file cannot be written.
    """
    try:
        with open(path, "w" if overwrite else "a", encoding="utf-8") as handle:
            handle.write(text + "\n")
    except OSError as exc:
        raise CLIError(f"cannot write output file '{path}': {exc}") from exc


def run_interactive(network, output_format, mode, max_transfers, preferred_lines, output_file):
    """Run the continuous query loop until the user quits or input ends.

    Returns:
        Process exit code (0).
    """
    print("Beijing Subway fare calculator.")
    print("Enter a query as 'Starting Station; Ending Station' (or 'q' to quit).")
    extra_query = {
        "max_transfers": max_transfers,
        "line_preference": preferred_lines[0] if preferred_lines else None,
    }
    first_write = True
    while True:
        try:
            raw = input("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in QUIT_COMMANDS:
            break
        try:
            start_raw, end_raw = split_query(text)
            start = resolve_station(network, start_raw, "Starting")
            end = resolve_station(network, end_raw, "Ending")
            summary = run_query(network, start, end, mode, max_transfers, preferred_lines)
            rendered = render_summary(summary, output_format, extra_query)
        except CLIError as exc:
            print(f"Error: {exc}")
            continue
        print(rendered)
        if output_file:
            try:
                write_output(rendered, output_file, first_write)
                first_write = False
            except CLIError as exc:
                print(f"Error: {exc}")
    return 0


def main(argv=None):
    """CLI entry point. Returns the process exit code."""
    args = parse_args(argv)

    try:
        data = load_subway_data()
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = DataManager(data).check_integrity()
        print(report.render())
        return 0 if report.ok else 1

    network = SubwayNetwork(data)
    for warning in network.warnings:
        print(f"Warning: {warning}", file=sys.stderr)

    preferred = []
    if args.line_preference:
        line = network.resolve_line(args.line_preference)
        if line is None:
            available = ", ".join(network.line_names())
            print(
                f"Error: line '{args.line_preference}' does not exist. Available lines: {available}",
                file=sys.stderr,
            )
            return 2
        preferred.append(line)

    return run_interactive(
        network,
        output_format=args.output_format,
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
        output_file=args.output_file,
    )
