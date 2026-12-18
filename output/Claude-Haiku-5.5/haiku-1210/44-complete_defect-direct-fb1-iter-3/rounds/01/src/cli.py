"""Command-line interface: argument parsing, input validation, and the query loop."""

import argparse
import difflib
import sys

from data_loader import DATA_FILE_PATH, load_subway_data
from data_manager import DataManager
from fare_calculator import Sum_money  # noqa: F401  (fare is computed inside report)
from network import build_network
from pathfinding import (
    MODE_SHORTEST_DISTANCE,
    VALID_MODES,
    PathfindingConfig,
    ShortestPath,
)
from report import build_report, format_text, to_json

PROMPT = "Enter 'Starting Station; Ending Station' (or 'quit' to exit): "
QUIT_WORDS = ("quit", "exit", "q")


class QueryError(Exception):
    """Base class for user-facing query errors."""


class InputFormatError(QueryError):
    """The input line does not follow the 'Start; End' format."""


class StationNotFoundError(QueryError):
    """A station name does not match any official station."""


class LogicError(QueryError):
    """The query is logically invalid (e.g. identical start and end)."""


class PathNotFoundError(QueryError):
    """No route exists between the two stations under the given constraints."""


def parse_query(text):
    """Split 'Starting Station; Ending Station' into two stripped names."""
    format_message = "Input format incorrect, please use 'Starting Station; Ending Station' format"
    if text.count(";") != 1:
        raise InputFormatError(format_message)
    start, end = (part.strip() for part in text.split(";"))
    if not start or not end:
        raise InputFormatError(format_message)
    return start, end


def resolve_station(name, network, role="Starting"):
    """Return the official station name matching the user's input.

    Matching is case-insensitive and ignores surrounding whitespace.
    """
    if name in network.station_to_number:
        return name
    lowered = {station.casefold(): station for station in network.station_to_number}
    key = name.casefold()
    if key in lowered:
        return lowered[key]
    message = f"{role} station '{name}' does not exist, please check the station name"
    suggestions = difflib.get_close_matches(name, network.station_names(), n=3, cutoff=0.6)
    if suggestions:
        message += f". Did you mean: {', '.join(suggestions)}?"
    raise StationNotFoundError(message)


def validate_stations(start, end, network):
    """Standardize both station names and check the logic of the query."""
    start_name = resolve_station(start, network, role="Starting")
    end_name = resolve_station(end, network, role="Ending")
    if start_name == end_name:
        raise LogicError("Starting station cannot be the same as the ending station")
    return start_name, end_name


def compute_report(network, start_name, end_name, config):
    """Run the path search and build the report for one query."""
    source = network.number_of(start_name)
    target = network.number_of(end_name)
    try:
        search = ShortestPath(network.graph, source, config)
        nodes, edges = search.path_with_edges(target)
        transfer_count = search.get_transfer_count(target)
    except Exception as exc:  # defensive: any search failure is reported to the user
        raise QueryError(f"Path calculation failed: {exc}") from exc
    if not nodes or not edges:
        raise PathNotFoundError(
            f"No route found from '{start_name}' to '{end_name}' with the current settings"
        )
    try:
        return build_report(network, start_name, end_name, config, nodes, edges, transfer_count)
    except Exception as exc:
        raise QueryError(f"Fare calculation failed: {exc}") from exc


def emit_report(report, output_format, output_file, out):
    """Print the report and optionally append it to the output file."""
    rendered = format_text(report) if output_format == "text" else to_json(report)
    out.write(rendered + "\n")
    if output_file:
        try:
            with open(output_file, "a", encoding="utf-8") as handle:
                handle.write(rendered + "\n")
        except OSError as exc:
            out.write(f"Error: could not write output file '{output_file}': {exc}\n")


def _non_negative_int(value):
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("must be a non-negative integer")
    return number


def build_parser():
    """Create the argument parser for the program."""
    parser = argparse.ArgumentParser(description="Beijing Subway fare calculation system")
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", dest="output_format", choices=("text", "json"), default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), comma separated, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser


def _print_check_result(result, out):
    out.write("Data integrity check\n")
    if not result["errors"] and not result["warnings"]:
        out.write("No problems found.\n")
    for message in result["errors"]:
        out.write(f"[ERROR] {message}\n")
    for message in result["warnings"]:
        out.write(f"[WARNING] {message}\n")
    out.write(f"Summary: {len(result['errors'])} error(s), {len(result['warnings'])} warning(s)\n")


def run_interactive(network, config, output_format, output_file, input_func, out):
    """Continuous query loop: keeps asking until the user quits or input ends."""
    while True:
        try:
            raw = input_func(PROMPT)
        except EOFError:
            out.write("\n")
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in QUIT_WORDS:
            break
        try:
            start, end = parse_query(text)
            start_name, end_name = validate_stations(start, end, network)
            report = compute_report(network, start_name, end_name, config)
            emit_report(report, output_format, output_file, out)
        except QueryError as exc:
            out.write(f"Error: {exc}\n")
    return 0


def main(argv=None, input_func=None, out=None):
    """Program entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    out = out if out is not None else sys.stdout
    input_func = input_func if input_func is not None else input

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except (OSError, ValueError) as exc:
        out.write(f"Error: failed to load subway data: {exc}\n")
        return 1

    if args.check_data:
        result = DataManager(data).check_integrity()
        _print_check_result(result, out)
        return 0 if not result["errors"] else 1

    network = build_network(data)
    if network.skipped_connections:
        out.write(f"Warning: {len(network.skipped_connections)} connection(s) skipped "
                  f"because they reference unknown stations\n")

    preferred = []
    if args.line_preference:
        preferred = [item.strip() for item in args.line_preference.split(",") if item.strip()]
        known = set(network.line_names())
        for line in preferred:
            if line not in known:
                out.write(f"Warning: line '{line}' is not a known subway line\n")

    try:
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                                   preferred_lines=preferred)
    except ValueError as exc:
        out.write(f"Error: {exc}\n")
        return 2

    return run_interactive(network, config, args.output_format, args.output_file, input_func, out)
