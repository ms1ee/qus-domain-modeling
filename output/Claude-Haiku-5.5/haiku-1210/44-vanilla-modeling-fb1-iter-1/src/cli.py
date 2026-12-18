"""Command-line interface: argument parsing, input validation and query loop."""

import argparse
import sys

from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from network import SubwayNetwork
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES
from report import format_json, format_text, write_report
from route_service import RouteError, RouteResult, compute_route  # noqa: F401

EXIT_WORDS = {"quit", "exit", "q"}
INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class QueryError(Exception):
    """Raised for invalid user queries (format, unknown station, logic)."""


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (interactive query mode).",
    )
    parser.add_argument(
        "--output_file", default=None,
        help="Write the latest query result to this file (overwrites previous content).",
    )
    parser.add_argument(
        "--format", dest="format", choices=("text", "json"), default="text",
        help="Output format: text (console) or json (structured data). Default: text.",
    )
    parser.add_argument(
        "--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
        help="Path query mode. Default: shortest_distance.",
    )
    parser.add_argument(
        "--max_transfers", type=int, default=None,
        help="Maximum number of transfers allowed.",
    )
    parser.add_argument(
        "--line_preference", default=None,
        help="Preferred line name(s), comma-separated, e.g. \"Line 1\".",
    )
    parser.add_argument(
        "--check_data", action="store_true",
        help="Run data integrity checks and exit.",
    )
    return parser


def parse_query(text):
    """Split 'Starting Station; Ending Station' into two raw names.

    Raises:
        QueryError: If the format is wrong.
    """
    normalized = text.replace("\uff1b", ";")
    if normalized.count(";") != 1:
        raise QueryError(INPUT_FORMAT_MESSAGE)
    start, end = (part.strip() for part in normalized.split(";"))
    if not start or not end:
        raise QueryError(INPUT_FORMAT_MESSAGE)
    return start, end


def resolve_station(network, raw, role):
    """Standardise a station name and verify that it exists.

    Args:
        role: "Starting" or "Ending", used in error messages.

    Returns:
        str: The official station name.
    """
    official = network.standardize_station_name(raw)
    if official is None:
        message = f"{role} station '{raw}' does not exist, please check the station name"
        suggestions = network.suggest_stations(raw)
        if suggestions:
            message += f". Did you mean: {', '.join(suggestions)}?"
        raise QueryError(message)
    return official


def run_query(network, text, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
    """Validate a raw query string and compute the route.

    Returns:
        RouteResult

    Raises:
        QueryError: On format, existence, or logic errors.
        RouteError: On path or fare calculation failures.
    """
    raw_start, raw_end = parse_query(text)
    start = resolve_station(network, raw_start, "Starting")
    end = resolve_station(network, raw_end, "Ending")
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")
    return compute_route(network, start, end, mode, max_transfers, preferred_lines)


def render_result(result, output_format):
    """Render a route result in the requested format."""
    if output_format == "json":
        return format_json(result)
    return format_text(result)


def parse_line_preference(text, network):
    """Parse the --line_preference value, ignoring unknown lines with a warning."""
    if not text:
        return []
    known = set(network.lines())
    preferred = []
    for name in (part.strip() for part in text.split(",")):
        if not name:
            continue
        if name in known:
            preferred.append(name)
        else:
            print(f"Warning: unknown line '{name}' ignored for line preference", file=sys.stderr)
    return preferred


def _print_integrity_report(network):
    """Run the data integrity check and print the findings."""
    issues = network.check_integrity()
    if not issues:
        print("Data integrity check passed: no issues found.")
    else:
        for issue in issues:
            print(issue)
    print(
        f"Summary: {len(network.station_names())} stations, "
        f"{network.graph.edge_count} connections, {len(issues)} issue(s)"
    )
    return 1 if any(issue.startswith("ERROR") for issue in issues) else 0


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        network = SubwayNetwork.from_data(data)
    except (ValueError, KeyError, TypeError) as exc:
        print(f"Error: failed to build subway network: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return _print_integrity_report(network)

    preferred = parse_line_preference(args.line_preference, network)

    print("Beijing Subway Fare Calculator")
    print("Enter a query as 'Starting Station; Ending Station' (type 'quit' to exit).")
    while True:
        try:
            text = input("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not text.strip():
            continue
        if text.strip().lower() in EXIT_WORDS:
            break

        try:
            result = run_query(
                network, text, mode=args.mode,
                max_transfers=args.max_transfers, preferred_lines=preferred,
            )
        except (QueryError, RouteError) as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: never crash the interactive loop
            print(f"Error: unexpected failure during path calculation: {exc}")
            continue

        output = render_result(result, args.format)
        print(output)

        if args.output_file:
            try:
                write_report(output, args.output_file)
            except OSError as exc:
                print(f"Error: cannot write output file '{args.output_file}': {exc}")
    return 0
