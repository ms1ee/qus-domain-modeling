"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import sys

from errors import DataError, InputFormatError, InvalidQueryError, StationNotFoundError, SubwayError
from path_report import FORMAT_JSON, FORMAT_TEXT, export_results, render_single
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig
from route_planner import plan_route
from subway_network import SubwayNetwork

PROMPT = "Enter query as 'Starting Station; Ending Station' (or 'quit' to exit): "
EXIT_COMMANDS = ("quit", "exit", "q")


def _non_negative_int(value):
    """argparse type: parse a non-negative integer."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: '{value}'") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value must be non-negative")
    return number


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (shortest path and fare).")
    parser.add_argument("--output_file", default=None,
                        help="export query results to this file")
    parser.add_argument("--format", choices=(FORMAT_TEXT, FORMAT_JSON), default=FORMAT_TEXT,
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def parse_query(text):
    """Split a 'Starting Station; Ending Station' query into its two parts.

    Raises:
        InputFormatError: If the format is incorrect.
    """
    message = "Input format incorrect, please use 'Starting Station; Ending Station' format"
    if text is None or not text.strip():
        raise InputFormatError(message)
    parts = text.split(";")
    if len(parts) != 2:
        raise InputFormatError(message)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(message)
    return start, end


def resolve_station(network, name, role):
    """Standardize a station name or raise StationNotFoundError with the role."""
    std = network.standardize_station(name)
    if std is None:
        raise StationNotFoundError(name, role)
    return std


def run_query(network, text, config):
    """Validate a raw query string and compute its route."""
    start_input, end_input = parse_query(text)
    start = resolve_station(network, start_input, "Starting")
    end = resolve_station(network, end_input, "Ending")
    if start == end:
        raise InvalidQueryError("Starting station cannot be the same as the ending station")
    return plan_route(network, start, end, config)


def run_interactive(network, config, fmt, output_file, out=print, read=input):
    """Run the continuous query loop until the user quits.

    Args:
        network: SubwayNetwork instance.
        config: PathfindingConfig applied to every query.
        fmt: 'text' or 'json' console/file format.
        output_file: Optional path; all results of this session are written to it.
        out: Output callable (injectable for testing).
        read: Input callable (injectable for testing).

    Returns:
        Process exit code (0).
    """
    session = []
    out("Beijing Subway fare calculator. Type 'quit' to exit.")
    while True:
        try:
            raw = read(PROMPT)
        except (EOFError, KeyboardInterrupt):
            out("")
            break

        text = raw.strip()
        if text.lower() in EXIT_COMMANDS:
            break

        try:
            result = run_query(network, text, config)
        except SubwayError as exc:
            out(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: never crash the session
            out(f"Error: unexpected failure while calculating the route: {exc}")
            continue

        out(render_single(result, fmt))

        if output_file:
            session.append(result)
            try:
                export_results(session, output_file, fmt)
                out(f"Results written to {output_file}")
            except OSError as exc:
                out(f"Error: cannot write output file: {exc}")
    return 0


def _match_line(network, name):
    """Return the official line name for user input, or None."""
    return network.standardize_line(name)


def main(argv=None) -> int:
    """Entry point for the CLI. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        network = SubwayNetwork.from_file()
    except DataError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        problems = network.check_integrity()
        if problems:
            print("Data integrity check found problems:")
            for problem in problems:
                print(f"  - {problem}")
            return 1
        print(f"Data integrity check passed: {len(network.station_names())} stations, "
              f"{len(network.connections())} connections, {len(network.all_lines())} lines.")
        return 0

    preferred = []
    if args.line_preference:
        line = _match_line(network, args.line_preference)
        if line is None:
            print(f"Error: unknown line '{args.line_preference}'", file=sys.stderr)
            return 2
        preferred = [line]

    try:
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                                   preferred_lines=preferred)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    return run_interactive(network, config, args.format, args.output_file)
