"""
Command-line interface for the Beijing Subway fare calculation system.

Runs an interactive loop that accepts "Starting Station; Ending Station"
queries, validates input, computes the optimal route and fare, and prints or
exports the result. Command-line options configure the output format, query
mode, transfer limit, line preference and data checks.
"""

import argparse
import difflib
import re
import sys

import path_report
from data_loader import DATA_FILE_PATH, load_subway_data
from network import StationNotFoundError, SubwayNetwork
from pathfinding import (PathfindingConfig, PathNotFoundError, ShortestPath,
                         VALID_MODES)

SEPARATOR_PATTERN = re.compile(r"[;；,，]")
EXIT_WORDS = ("q", "quit", "exit")
PROMPT = "Enter 'Starting Station; Ending Station' (or 'q' to quit): "
FORMAT_ERROR_MESSAGE = ("Input format incorrect, please use "
                        "'Starting Station; Ending Station' format")


class InputFormatError(ValueError):
    """Raised when the user input does not match the expected query format."""


def parse_query(text):
    """Split a query string into (starting station, ending station) raw names.

    Accepts ';', '；', ',' or '，' as separators.

    Raises:
        InputFormatError: If the format is invalid.
    """
    parts = SEPARATOR_PATTERN.split(text)
    if len(parts) != 2:
        raise InputFormatError(FORMAT_ERROR_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(FORMAT_ERROR_MESSAGE)
    return start, end


def resolve_station(network, raw, role):
    """Map a user-entered name to an official station name.

    Args:
        network: SubwayNetwork instance.
        raw: Name entered by the user.
        role: "Starting" or "Ending", used in error messages.

    Raises:
        StationNotFoundError: If no official station matches.
    """
    official = network.standardize_name(raw)
    if official is None:
        message = (f"{role} station '{raw}' does not exist, "
                   f"please check the station name")
        suggestions = difflib.get_close_matches(raw, network.station_names(), n=3, cutoff=0.6)
        if suggestions:
            message += f" (did you mean: {', '.join(suggestions)}?)"
        raise StationNotFoundError(message)
    return official


def run_query(network, start_raw, end_raw, config):
    """Execute a full query and return the path summary dictionary.

    Raises:
        InputFormatError, StationNotFoundError, PathNotFoundError, ValueError.
    """
    start = resolve_station(network, start_raw, "Starting")
    end = resolve_station(network, end_raw, "Ending")
    if start == end:
        raise ValueError("Starting station cannot be the same as the ending station")

    source = network.number_of(start)
    target = network.number_of(end)
    shortest = ShortestPath(network.graph, source, config)
    nodes, edges = shortest.path_with_edges(target)

    query = {
        "start": start,
        "end": end,
        "mode": config.mode,
        "max_transfers": config.max_transfers,
        "line_preference": config.preferred_lines[0] if config.preferred_lines else None,
    }
    return path_report.build_path_summary(network, query, nodes, edges)


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation and route query system.")
    parser.add_argument("--output_file", default=None,
                        help="export query results to this file")
    parser.add_argument("--format", dest="output_format", choices=("text", "json"),
                        default="text", help="output format (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser


def run_check_data(network):
    """Print the data integrity report and return an exit code."""
    stats = network.statistics()
    print("Data statistics: {stations} stations, {connections} connections, "
          "{lines} lines".format(**stats))
    issues = network.check_integrity()
    if not issues:
        print("Data integrity check passed: no issues found.")
        return 0
    for issue in issues:
        print(issue)
    errors = [issue for issue in issues if issue.startswith("ERROR")]
    print(f"Check finished: {len(errors)} error(s), {len(issues) - len(errors)} warning(s).")
    return 1 if errors else 0


def main(argv=None):
    """Entry point of the CLI. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        network = SubwayNetwork(load_subway_data(DATA_FILE_PATH))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_check_data(network)

    preferred = [args.line_preference.strip()] if args.line_preference else []
    if preferred and preferred[0] not in network.lines():
        print(f"Warning: line '{preferred[0]}' is not part of the network; "
              f"the preference will have no effect.", file=sys.stderr)

    config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                               preferred_lines=preferred)
    try:
        config.validate()
    except ValueError as exc:
        parser.error(str(exc))

    print("Beijing Subway Fare Calculator")
    print(f"Mode: {config.mode}  |  Output: {args.output_format}  |  "
          f"Max transfers: {config.max_transfers if config.max_transfers is not None else 'unlimited'}")
    print("Type a query such as 'Pingguoyuan; Sihui East' and press Enter.")

    results = []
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
            start_raw, end_raw = parse_query(text)
            summary = run_query(network, start_raw, end_raw, config)
        except InputFormatError as exc:
            print(f"Error: {exc}")
            continue
        except StationNotFoundError as exc:
            print(f"Error: {exc}")
            continue
        except PathNotFoundError as exc:
            print(f"Error: no route found ({exc})")
            continue
        except ValueError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: keep the session alive
            print(f"Error: unexpected failure during calculation: {exc}")
            continue

        results.append(summary)
        print(path_report.render(summary, args.output_format))

        if args.output_file:
            try:
                path_report.write_output(args.output_file, results, args.output_format)
                print(f"Results saved to {args.output_file}")
            except OSError as exc:
                print(f"Error: could not write output file: {exc}")

    return 0
