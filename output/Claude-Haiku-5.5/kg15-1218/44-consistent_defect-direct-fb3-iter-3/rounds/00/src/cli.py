"""Command-line interface of the Beijing Subway fare calculation system."""

import argparse
import re
import sys

from data_checker import run_integrity_check
from data_loader import DataLoadError, load_subway_data
from fare_calculator import Sum_money  # noqa: F401  (fare is computed via path_report)
from path_report import (
    build_json_report,
    build_summary,
    build_text_report,
    to_json_text,
)
from pathfinding import (
    MODES,
    MODE_SHORTEST_DISTANCE,
    NoRouteError,
    PathfindingConfig,
    find_path_by_mode,
)
from subway_network import StationNotFoundError, SubwayNetwork

EXIT_COMMANDS = ("quit", "exit", "q")
FORMAT_CHOICES = ("text", "json")
# Accept comma (ASCII or full-width) and semicolon as separators.
SEPARATOR_PATTERN = re.compile(r"[,;\uff0c\uff1b]")
INPUT_FORMAT_HINT = (
    "Input format incorrect, please use 'Starting Station; Ending Station' format"
)
PROMPT = "Enter query ('Starting Station; Ending Station', or 'quit'): "


class QueryError(Exception):
    """User-facing error raised while processing a query."""


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="beijing_subway_fare",
        description="Beijing Subway fare calculation and route query system.",
    )
    parser.add_argument("--output_file", default=None,
                        help="write the latest query result to this file")
    parser.add_argument("--format", dest="output_format", choices=FORMAT_CHOICES,
                        default="text", help="output format: text or json")
    parser.add_argument("--mode", choices=MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), comma separated, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def parse_query(text):
    """Split 'Starting Station; Ending Station' into two names.

    Raises:
        QueryError: if the input does not contain exactly two non-empty parts.
    """
    parts = [p.strip() for p in SEPARATOR_PATTERN.split(text)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise QueryError(INPUT_FORMAT_HINT)
    return parts[0], parts[1]


def parse_line_preference(value):
    """Turn the --line_preference value into a list of line names."""
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def resolve_endpoint(network, text, role):
    """Resolve one endpoint to an official station name."""
    try:
        return network.resolve_station(text)
    except StationNotFoundError as exc:
        raise QueryError(
            f"{role} station '{text}' does not exist, please check the station name"
        ) from exc


def answer_query(network, text, config, output_format):
    """Process one query line.

    Returns:
        (notes, body, summary): informational notes, rendered report and summary.

    Raises:
        QueryError: for any user-facing failure.
    """
    start_text, end_text = parse_query(text)
    start_name = resolve_endpoint(network, start_text, "Starting")
    end_name = resolve_endpoint(network, end_text, "Ending")

    notes = []
    if start_name != start_text:
        notes.append(f"Starting station '{start_text}' matched to '{start_name}'")
    if end_name != end_text:
        notes.append(f"Ending station '{end_text}' matched to '{end_name}'")

    if start_name == end_name:
        raise QueryError("Starting station cannot be the same as the ending station")

    source = network.get_station_number(start_name)
    target = network.get_station_number(end_name)
    try:
        route = find_path_by_mode(network, source, target, config)
    except NoRouteError as exc:
        raise QueryError(
            f"No route found between '{start_name}' and '{end_name}' "
            "under the current settings (check --max_transfers / --line_preference)"
        ) from exc
    except Exception as exc:  # defensive: path calculation must not crash the CLI
        raise QueryError(f"Path calculation failed: {exc}") from exc

    try:
        summary = build_summary(route)
    except Exception as exc:  # defensive: fare calculation must not crash the CLI
        raise QueryError(f"Fare calculation failed: {exc}") from exc

    if output_format == "json":
        report = build_json_report(
            network, route, summary, start_name, end_name,
            config.max_transfers, config.preferred_lines,
        )
        body = to_json_text(report)
    else:
        body = build_text_report(network, route, summary, start_name, end_name)
    return notes, body, summary


def write_output_file(path, content):
    """Write query output to a file (UTF-8). Raises OSError on failure."""
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)
        if not content.endswith("\n"):
            handle.write("\n")


def run_query_loop(network, config, output_format, output_file):
    """Run the interactive continuous query loop until the user quits."""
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
            notes, body, summary = answer_query(network, text, config, output_format)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # last-resort guard for long-running sessions
            print(f"Unexpected error while processing query: {exc}")
            continue

        for note in notes:
            print(f"Note: {note}")

        if output_file:
            try:
                write_output_file(output_file, body)
            except OSError as exc:
                print(f"Error: cannot write output file '{output_file}': {exc}")
                continue
            print(f"Result saved to {output_file}")
            print(f"Fare: {summary.fare} yuan")
        else:
            print(body)


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        network = SubwayNetwork(load_subway_data())
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = run_integrity_check(network)
        print(report.render())
        return 0 if report.is_ok() else 1

    preferred = parse_line_preference(args.line_preference)
    known_lines = set(network.all_lines())
    for line in preferred:
        if line not in known_lines:
            print(f"Warning: line preference '{line}' is not a known line")

    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except ValueError as exc:
        parser.error(str(exc))

    print("Beijing Subway Fare Calculation System")
    print(f"Mode: {config.mode}  |  Format: {args.output_format}  |  "
          f"Max transfers: {config.max_transfers if config.max_transfers is not None else 'unlimited'}")
    print("Type 'quit' to exit.")

    run_query_loop(network, config, args.output_format, args.output_file)
    return 0
