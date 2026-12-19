"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import re
import sys

from data_loader import DataLoadError, load_subway_data
from data_manager import check_data_integrity
from pathfinding import VALID_MODES, PathfindingConfig
from route_planner import plan_route
from route_report import export_report, format_json, format_text
from subway_network import SubwayNetwork, SubwayNetworkError, StationNotFoundError

INPUT_FORMAT_ERROR = ("Input format incorrect, please use "
                      "'Starting Station; Ending Station' format")
QUIT_COMMANDS = {"quit", "exit", "q"}
_SEPARATOR_PATTERN = re.compile(r"[;,\uff1b\uff0c]")


class InputFormatError(ValueError):
    """Raised when a query string does not match the expected format."""


def parse_query(text):
    """Split a query into ``(starting_station, ending_station)``.

    Accepts ``;`` or ``,`` (and their full-width forms) as separators.

    Raises:
        InputFormatError: If the text does not contain exactly two non-empty parts.
    """
    parts = [p.strip() for p in _SEPARATOR_PATTERN.split(text)]
    if len(parts) != 2 or not all(parts):
        raise InputFormatError(INPUT_FORMAT_ERROR)
    return parts[0], parts[1]


def parse_line_preference(value):
    """Parse a comma-separated line preference string into a list."""
    if not value:
        return []
    return [p.strip() for p in value.split(",") if p.strip()]


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (interactive CLI).")
    parser.add_argument("--output_file", default=None,
                        help="Export the most recent query result to this file.")
    parser.add_argument("--format", dest="output_format", choices=("text", "json"),
                        default="text", help="Output format (default: text).")
    parser.add_argument("--mode", choices=VALID_MODES, default="shortest_distance",
                        help="Path query mode (default: shortest_distance).")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of transfers allowed.")
    parser.add_argument("--line_preference", default="",
                        help="Preferred line(s), comma-separated, e.g. \"Line 1\".")
    parser.add_argument("--check_data", action="store_true",
                        help="Run data integrity check and exit.")
    return parser


def build_config(args):
    """Build a ``PathfindingConfig`` from parsed arguments.

    Raises:
        ValueError: If an argument value is invalid.
    """
    return PathfindingConfig(mode=args.mode,
                             max_transfers=args.max_transfers,
                             preferred_lines=parse_line_preference(args.line_preference))


def run_query(network, start, end, config, output_format):
    """Plan a route and render it in the requested format."""
    result = plan_route(network, start, end, config)
    if output_format == "json":
        return format_json(result)
    return format_text(result)


def interactive_session(network, args, input_func=input, output_func=print):
    """Run the continuous query loop until the user quits.

    Each successful query is printed and, if ``--output_file`` is given,
    written to that file (overwriting the previous export).

    Returns:
        int: Process exit code (0 on normal exit).
    """
    config = build_config(args)
    output_func("Beijing Subway fare calculator. Enter 'Starting Station; Ending Station' "
                "to query, or 'quit' to exit.")
    while True:
        try:
            text = input_func("> ")
        except (EOFError, KeyboardInterrupt):
            output_func("")
            break
        text = (text or "").strip()
        if not text:
            continue
        if text.lower() in QUIT_COMMANDS:
            break

        try:
            start, end = parse_query(text)
            report = run_query(network, start, end, config, args.output_format)
        except InputFormatError as exc:
            output_func(str(exc))
            continue
        except StationNotFoundError as exc:
            output_func(str(exc))
            continue
        except SubwayNetworkError as exc:
            output_func(f"Query error: {exc}")
            continue
        except ValueError as exc:
            output_func(f"Invalid query: {exc}")
            continue
        except Exception as exc:  # defensive: keep the session alive
            output_func(f"Unexpected error during query: {exc}")
            continue

        output_func(report)
        if args.output_file:
            try:
                path = export_report(report, args.output_file)
                output_func(f"Result exported to {path}")
            except OSError as exc:
                output_func(f"Export failed: {exc}")
    return 0


def main(argv=None):
    """CLI entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        config = build_config(args)
    except ValueError as exc:
        parser.error(str(exc))
        return 2

    try:
        data = load_subway_data()
        network = SubwayNetwork(data)
    except (DataLoadError, KeyError, TypeError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = check_data_integrity(network)
        print(report.render())
        return 0 if report.ok else 1

    for line in config.preferred_lines:
        if line not in network.lines:
            print(f"Warning: line preference '{line}' is not a known line", file=sys.stderr)

    return interactive_session(network, args)
