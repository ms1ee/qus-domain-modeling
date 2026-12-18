"""Command-line interface: argument parsing, validation and interactive loop."""

import argparse
import re
import sys

from data_check import format_check_report, run_integrity_check
from data_loader import DATA_FILE_PATH, load_subway_data
from network import SubwayNetwork
from pathfinding import MODES, PathfindingConfig, ShortestPath
from report import build_path_summary, format_json, format_text

QUIT_COMMANDS = ("quit", "exit", "q")
HELP_COMMANDS = ("help", "?")

HELP_TEXT = (
    "Enter a query as 'Starting Station; Ending Station' (a comma also works).\n"
    "Type 'help' for this message and 'quit' to exit."
)


class CLIError(Exception):
    """Base class for user-facing errors."""


class QueryError(CLIError):
    """Raised for invalid user input (format, unknown stations, same station)."""


class RouteError(CLIError):
    """Raised when a route cannot be computed or priced."""


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(description="Beijing Subway fare calculation system")
    parser.add_argument("--output_file", default=None,
                        help="Write query results to this file")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="Output format (default: text)")
    parser.add_argument("--mode", choices=list(MODES), default="shortest_distance",
                        help="Path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line name, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="Run data integrity check and exit")
    return parser


def parse_query(text):
    """Split 'Starting Station; Ending Station' into two raw names.

    Raises:
        QueryError: If the format is incorrect.
    """
    parts = [p.strip() for p in re.split(r"[;；,，]", text)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise QueryError("Input format incorrect, please use 'Starting Station; Ending Station' format")
    return parts[0], parts[1]


def validate_query(network, start_text, end_text):
    """Resolve and validate both station names.

    Returns:
        tuple: (official start name, official end name).

    Raises:
        QueryError: If a station does not exist or both stations are the same.
    """
    start = network.resolve_station(start_text)
    if start is None:
        hint = _suggest(network, start_text)
        raise QueryError(
            f"Starting station '{start_text}' does not exist, please check the station name{hint}"
        )
    end = network.resolve_station(end_text)
    if end is None:
        hint = _suggest(network, end_text)
        raise QueryError(
            f"Ending station '{end_text}' does not exist, please check the station name{hint}"
        )
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")
    return start, end


def _suggest(network, text):
    suggestions = network.suggest_stations(text)
    if suggestions:
        return " (did you mean: " + ", ".join(suggestions) + "?)"
    return ""


def compute_route(network, start, end, config):
    """Compute and summarize the route between two official station names.

    Returns:
        dict: The route summary.

    Raises:
        RouteError: If no route exists or the route cannot be priced.
    """
    try:
        finder = ShortestPath(network.graph, network.number_of(start), config)
    except (ValueError, KeyError) as exc:
        raise RouteError(f"Path calculation failed: {exc}") from exc
    target = network.number_of(end)
    if not finder.has_path_to(target):
        raise RouteError(
            f"No route found from '{start}' to '{end}' with the current settings "
            "(check --max_transfers / --line_preference)"
        )
    try:
        nodes, edges = finder.path_with_edges(target)
        transfers = finder.get_transfer_count(target)
    except ValueError as exc:
        raise RouteError(f"Path calculation failed: {exc}") from exc

    query_info = {
        "start": start,
        "end": end,
        "mode": config.mode,
        "max_transfers": config.max_transfers,
        "line_preference": config.preferred_lines[0] if config.preferred_lines else None,
    }
    try:
        return build_path_summary(network, query_info, nodes, edges, transfers)
    except ValueError as exc:
        raise RouteError(f"Fare calculation failed: {exc}") from exc


def render(summary, fmt):
    """Render a summary in the requested format."""
    return format_json(summary) if fmt == "json" else format_text(summary)


def run_session(network, config, fmt, out_file=None, input_func=input):
    """Run the interactive continuous-query loop.

    Args:
        network: Loaded SubwayNetwork.
        config: PathfindingConfig applied to every query.
        fmt: 'text' or 'json'.
        out_file: Optional open file handle; results are appended to it.
        input_func: Input function (injectable for testing).
    """
    print(HELP_TEXT)
    while True:
        try:
            raw = input_func("\nQuery> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        lowered = text.lower()
        if lowered in QUIT_COMMANDS:
            break
        if lowered in HELP_COMMANDS:
            print(HELP_TEXT)
            continue
        try:
            start_text, end_text = parse_query(text)
            start, end = validate_query(network, start_text, end_text)
            summary = compute_route(network, start, end, config)
            rendered = render(summary, fmt)
        except CLIError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # Safety net: keep the session alive.
            print(f"Error: unexpected failure while answering the query: {exc}")
            continue
        print(rendered)
        if out_file is not None:
            try:
                out_file.write(rendered + "\n\n")
                out_file.flush()
            except OSError as exc:
                print(f"Warning: could not write to output file: {exc}")


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    args = build_arg_parser().parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
        network = SubwayNetwork(data)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = run_integrity_check(network)
        print(format_check_report(report))
        return 0 if report.ok else 1

    preferred = []
    if args.line_preference:
        line = network.resolve_line(args.line_preference)
        if line is None:
            print(f"Error: unknown line preference '{args.line_preference}'", file=sys.stderr)
            return 2
        preferred = [line]

    try:
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                                   preferred_lines=preferred)
    except ValueError as exc:
        print(f"Error: invalid configuration: {exc}", file=sys.stderr)
        return 2

    out_file = None
    if args.output_file:
        try:
            out_file = open(args.output_file, "w", encoding="utf-8")
        except OSError as exc:
            print(f"Error: cannot open output file: {exc}", file=sys.stderr)
            return 2
    try:
        run_session(network, config, args.format, out_file)
    finally:
        if out_file is not None:
            out_file.close()
    return 0
