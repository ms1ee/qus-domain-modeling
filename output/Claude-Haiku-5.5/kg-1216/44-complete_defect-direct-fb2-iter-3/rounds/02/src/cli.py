"""Command-line interface: argument parsing, input validation and the query loop."""

import argparse
import sys

from data_loader import load_subway_data
from data_manager import SubwayNetwork
from errors import SubwayError
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig
from reporting import render, write_report
from route_service import parse_query, query_route

PROMPT = "Enter query as 'Starting Station; Ending Station' (or 'quit' to exit): "
EXIT_WORDS = {"quit", "exit", "q"}


def build_parser():
    """Create the argument parser for the program."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation system (shortest path + fare).",
    )
    parser.add_argument("--output_file", default=None,
                        help="Append query results to this file.")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="Output format: text or json (default: text).")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_SHORTEST_DISTANCE,
                        help="Path query mode (default: shortest_distance).")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of allowed transfers.")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line(s), e.g. 'Line 1' or 'Line 1,Line 2'.")
    parser.add_argument("--check_data", action="store_true",
                        help="Run data integrity checks and exit.")
    return parser


def parse_line_preference(value):
    """Split a comma-separated line preference string into a list of names."""
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def run_integrity_check(network, out):
    """Print the result of the data integrity check.

    Returns:
        int: 0 if no ERROR-level issues were found, otherwise 1.
    """
    issues = network.check_integrity()
    out.write("Data integrity check\n")
    out.write(f"  Stations:    {network.graph.num_vertices}\n")
    out.write(f"  Connections: {network.graph.num_edges}\n")
    if not issues:
        out.write("  Result: no issues found\n")
        return 0
    errors = 0
    for level, message in issues:
        if level == "ERROR":
            errors += 1
        out.write(f"  [{level}] {message}\n")
    out.write(f"  Result: {len(issues)} issue(s), {errors} error(s)\n")
    return 1 if errors else 0


def run_interactive(network, config, fmt, output_file, input_func, out):
    """Run the continuous query loop until the user quits or input ends.

    Returns:
        int: Process exit code (0 on normal termination).
    """
    while True:
        try:
            line = input_func(PROMPT)
        except (EOFError, KeyboardInterrupt):
            out.write("\n")
            break
        if line is None:
            break
        text = line.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break
        try:
            start, end = parse_query(text)
            result = query_route(network, start, end, config)
            report = render(result, fmt)
            out.write(report + "\n")
            if output_file:
                write_report(report + "\n", output_file, append=True)
        except SubwayError as exc:
            out.write(f"Error: {exc}\n")
        except OSError as exc:
            out.write(f"Error: could not write output file: {exc}\n")
        except Exception as exc:  # keep the service alive on unexpected failures
            out.write(f"Unexpected error while processing query: {exc}\n")
    return 0


def main(argv=None, input_func=input, out=None):
    """Entry point of the CLI.

    Args:
        argv: Argument list (defaults to sys.argv[1:]).
        input_func: Function used to read user input (injectable for testing).
        out: Writable text stream for output (defaults to sys.stdout).

    Returns:
        int: Process exit code.
    """
    out = out or sys.stdout
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        data = load_subway_data()
        network = SubwayNetwork.from_data(data)
    except SubwayError as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1

    if args.check_data:
        return run_integrity_check(network, out)

    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=parse_line_preference(args.line_preference),
        )
    except ValueError as exc:
        parser.error(str(exc))

    out.write("Beijing Subway Fare Calculation System\n")
    out.write("Type 'quit' to exit.\n")
    return run_interactive(network, config, args.format, args.output_file, input_func, out)
