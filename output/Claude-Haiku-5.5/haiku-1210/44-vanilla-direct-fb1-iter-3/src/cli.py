"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import sys

from network import SubwayNetwork
from pathfinding import (
    MODE_SHORTEST_DISTANCE,
    VALID_MODES,
    PathfindingConfig,
    find_route,
)
from report import build_summary, render_json, render_text

PROMPT = "Enter 'Starting Station; Ending Station' (or 'quit' to exit): "
FORMAT_ERROR = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_WORDS = ("q", "quit", "exit")


class QueryError(Exception):
    """Raised for any user-facing problem with a query (input, station, path or fare)."""


def build_arg_parser():
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (shortest path and fare query)."
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", dest="format", choices=("text", "json"), default="text",
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), e.g. 'Line 1' or comma-separated list")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity checks and exit")
    return parser


def parse_query(text):
    """Split 'Starting Station; Ending Station' into two raw station names."""
    parts = text.split(";")
    if len(parts) != 2:
        raise QueryError(FORMAT_ERROR)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise QueryError(FORMAT_ERROR)
    return start, end


def resolve_station(network, raw, label):
    """Return the official station name for user input or raise QueryError."""
    name = network.standardize_name(raw)
    if name is None:
        raise QueryError(f"{label} '{raw}' does not exist, please check the station name")
    return name


def resolve_preferred_lines(network, raw):
    """Parse the --line_preference argument into canonical line names."""
    if not raw:
        return []
    lines = []
    for item in raw.split(","):
        item = item.strip()
        if not item:
            continue
        canonical = network.normalize_line(item)
        if canonical is None:
            raise ValueError(f"line '{item}' does not exist in the subway data")
        if canonical not in lines:
            lines.append(canonical)
    return lines


def process_query(network, config, text):
    """Run one complete query and return (query_info, summary).

    Raises:
        QueryError: with a user-friendly message on any failure.
    """
    raw_start, raw_end = parse_query(text)
    start = resolve_station(network, raw_start, "Starting station")
    end = resolve_station(network, raw_end, "Ending station")
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")

    try:
        route = find_route(network.graph,
                           network.station_to_number[start],
                           network.station_to_number[end],
                           config)
    except (ValueError, KeyError) as exc:
        message = exc.args[0] if exc.args else str(exc)
        raise QueryError(f"Path calculation failed: {message}") from None

    try:
        summary = build_summary(network, route)
    except (ValueError, TypeError, KeyError) as exc:
        raise QueryError(f"Fare calculation failed: {exc}") from None

    query = {
        "start": start,
        "end": end,
        "mode": config.mode,
        "max_transfers": config.max_transfers,
        "line_preference": list(config.preferred_lines),
    }
    return query, summary


def format_result(query, summary, output_format):
    if output_format == "json":
        return render_json(query, summary)
    return render_text(query, summary)


def save_result(path, content):
    """Append a rendered result to the output file."""
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(content + "\n")


def run_data_check(network):
    """Print integrity check results. Returns process exit code."""
    errors, warnings = network.check_integrity()
    print("Data integrity check")
    print(f"  Stations: {len(network.station_to_number)}")
    print(f"  Connections: {network.graph.num_edges()}")
    print(f"  Lines: {len(network.line_stations)}")
    if not errors and not warnings:
        print("  No problems found.")
    for message in errors:
        print(f"  ERROR: {message}")
    for message in warnings:
        print(f"  WARNING: {message}")
    print(f"Result: {len(errors)} error(s), {len(warnings)} warning(s)")
    return 1 if errors else 0


def run_interactive(network, config, output_format, output_file,
                    input_func=input, out=print):
    """Continuous query loop. Returns exit code 0 when the user quits."""
    out("Beijing Subway fare calculator. Type 'quit' to exit.")
    while True:
        try:
            line = input_func(PROMPT)
        except (EOFError, KeyboardInterrupt):
            out("")
            out("Goodbye.")
            break

        text = line.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            out("Goodbye.")
            break

        try:
            query, summary = process_query(network, config, text)
        except QueryError as exc:
            out(f"Error: {exc}")
            continue

        content = format_result(query, summary, output_format)
        out(content)

        if output_file:
            try:
                save_result(output_file, content)
                out(f"Result saved to {output_file}")
            except OSError as exc:
                out(f"Error: could not write output file '{output_file}': {exc}")
    return 0


def main(argv=None):
    """Entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be non-negative")

    try:
        network = SubwayNetwork()
    except (OSError, ValueError, KeyError) as exc:
        print(f"Failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_data_check(network)

    try:
        preferred = resolve_preferred_lines(network, args.line_preference)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    config = PathfindingConfig(mode=args.mode,
                               max_transfers=args.max_transfers,
                               preferred_lines=preferred)
    try:
        config.validate()
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    return run_interactive(network, config, args.format, args.output_file)
