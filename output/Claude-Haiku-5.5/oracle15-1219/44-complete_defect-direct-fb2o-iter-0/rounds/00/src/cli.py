"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse

from data_check import check_data_integrity
from data_loader import DataLoadError
from network import SubwayNetwork
from path_report import build_route_summary, format_json, format_text
from pathfinding import VALID_MODES, PathfindingConfig, ShortestPath

INPUT_FORMAT_HINT = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_WORDS = ("q", "quit", "exit")
PROMPT = "Enter query 'Starting Station; Ending Station' (or 'q' to quit): "


class QueryError(Exception):
    """Base class for errors that abort a single query but not the session."""


class InputFormatError(QueryError):
    """Raised when the query text does not follow the expected format."""


class StationNotFoundError(QueryError):
    """Raised when a station name is not part of the network."""


class RouteNotFoundError(QueryError):
    """Raised when no route satisfies the query constraints."""


def build_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation and optimal route query.")
    parser.add_argument("--output_file", default=None,
                        help="append each query result to this file")
    parser.add_argument("--format", dest="fmt", choices=("text", "json"), default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), comma separated, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def parse_line_preference(text):
    """Split a comma-separated line preference string into a list of line names."""
    if not text:
        return []
    return [part.strip() for part in text.split(",") if part.strip()]


def parse_query(text):
    """Split a 'Starting Station; Ending Station' query.

    Returns:
        tuple[str, str]: The raw starting and ending station names.

    Raises:
        InputFormatError: If the separator or station names are missing.
    """
    normalized = text.replace("\uff1b", ";")  # accept full-width semicolon too
    parts = normalized.split(";")
    if len(parts) != 2:
        raise InputFormatError(INPUT_FORMAT_HINT)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(INPUT_FORMAT_HINT)
    return start, end


def resolve_station(network, name, role):
    """Map user input to an official station name.

    Args:
        network: The SubwayNetwork.
        name: Station name as typed by the user.
        role: "Starting" or "Ending", used in the error message.

    Raises:
        StationNotFoundError: If the station does not exist.
    """
    resolved = network.resolve_station(name)
    if resolved is None:
        raise StationNotFoundError(
            f"{role} station '{name}' does not exist, please check the station name")
    return resolved


def run_query(network, start_text, end_text, config):
    """Compute the route and fare summary for one query.

    Returns:
        dict: Route summary as built by ``path_report.build_route_summary``.

    Raises:
        QueryError: For any validation, routing, or fare problem.
    """
    start = resolve_station(network, start_text, "Starting")
    end = resolve_station(network, end_text, "Ending")
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")

    try:
        searcher = ShortestPath(network.graph, network.number(start), config)
        target = network.number(end)
        if not searcher.has_path_to(target):
            raise RouteNotFoundError(
                f"no route found from '{start}' to '{end}' with the given constraints")
        numbers, edges = searcher.path_with_edges(target)
        names = [network.name_of(number) for number in numbers]
    except QueryError:
        raise
    except (ValueError, KeyError, IndexError) as exc:
        raise QueryError(f"path calculation failed: {exc}") from exc

    try:
        return build_route_summary(start, end, names, edges, config.mode,
                                   config.max_transfers, config.preferred_lines)
    except (ValueError, TypeError, ArithmeticError) as exc:
        raise QueryError(f"fare calculation failed: {exc}") from exc


def render(summary, fmt):
    """Render a summary in the requested output format."""
    if fmt == "json":
        return format_json(summary)
    return format_text(summary)


def append_to_file(path, text):
    """Append a rendered result to the output file."""
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(text + "\n\n")


def run_interactive(network, config, fmt, output_file):
    """Run the continuous query loop until the user quits or input ends."""
    while True:
        try:
            raw = input(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break

        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break

        try:
            start_text, end_text = parse_query(text)
            summary = run_query(network, start_text, end_text, config)
            output = render(summary, fmt)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # last-resort guard keeps the session alive
            print(f"Unexpected error while processing query: {exc}")
            continue

        print(output)
        print()
        if output_file:
            try:
                append_to_file(output_file, output)
            except OSError as exc:
                print(f"Warning: could not write output file '{output_file}': {exc}")
    print("Goodbye.")
    return 0


def main(argv=None):
    """Entry point for the CLI. Returns the process exit code."""
    args = build_parser().parse_args(argv)

    try:
        network = SubwayNetwork()
    except (DataLoadError, KeyError, TypeError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}")
        return 1

    if args.check_data:
        report = check_data_integrity(network)
        print(report.render())
        return 0 if report.passed else 1

    config = PathfindingConfig(args.mode, args.max_transfers,
                               parse_line_preference(args.line_preference))
    try:
        config.validate()
    except ValueError as exc:
        print(f"Error: invalid option: {exc}")
        return 2

    known_lines = set(network.lines())
    unknown = [line for line in config.preferred_lines if line not in known_lines]
    for line in unknown:
        print(f"Warning: line preference '{line}' is not a known subway line")

    print("Beijing Subway Fare Calculation System")
    print("Type 'Starting Station; Ending Station' to query, or 'q' to quit.")
    return run_interactive(network, config, args.fmt, args.output_file)
