"""Command-line interface: argument parsing, input validation and the query loop."""

import argparse
import sys

from data_loader import DataLoadError
from network import NetworkError, SubwayNetwork
from pathfinding import VALID_MODES, MODE_SHORTEST_DISTANCE, PathfindingConfig
from reporting import FORMAT_TEXT, SUPPORTED_FORMATS, render
from route_service import QueryError, SubwayError, compute_route


INPUT_HINT = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_COMMANDS = ("quit", "exit", "q")


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation and route query tool.",
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", dest="format", choices=SUPPORTED_FORMATS,
                        default=FORMAT_TEXT, help="output format (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), e.g. 'Line 1' (comma-separated for several)")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser.parse_args(argv)


def build_config(args):
    """Create a PathfindingConfig from parsed arguments.

    Raises:
        ValueError: if the arguments are invalid.
    """
    preferred = []
    if args.line_preference:
        preferred = [p.strip() for p in args.line_preference.split(",") if p.strip()]
    return PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
    )


def parse_query(text):
    """Split 'Starting Station; Ending Station' into two stripped names.

    Raises:
        QueryError: if the format is wrong.
    """
    if text.count(";") != 1:
        raise QueryError(INPUT_HINT)
    start, end = (part.strip() for part in text.split(";"))
    if not start or not end:
        raise QueryError(INPUT_HINT)
    return start, end


def resolve_station(network, name, role):
    """Standardise a station name, raising QueryError if it does not exist."""
    official = network.standard_name(name)
    if official is None:
        raise QueryError(
            f"{role} station '{name}' does not exist, please check the station name"
        )
    return official


def run_query(network, text, config, fmt):
    """Validate one query string, compute the route and return the rendered report."""
    start_input, end_input = parse_query(text)
    start = resolve_station(network, start_input, "Starting")
    end = resolve_station(network, end_input, "Ending")
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")
    result = compute_route(network, start, end, config)
    return render(result, fmt)


def write_report(output_file, report):
    """Append a report to the output file."""
    with open(output_file, "a", encoding="utf-8") as fh:
        fh.write(report + "\n\n")


def run_interactive(network, config, fmt, output_file=None,
                    input_func=input, out=None):
    """Run the continuous query loop until the user quits or input ends.

    Returns:
        int: process exit code (0).
    """
    out = out if out is not None else sys.stdout
    print("Beijing Subway Fare Calculator", file=out)
    print("Enter a query as 'Starting Station; Ending Station' (or 'quit' to exit).", file=out)

    while True:
        try:
            raw = input_func("Query> ")
        except (EOFError, KeyboardInterrupt):
            print(file=out)
            break

        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break

        try:
            report = run_query(network, text, config, fmt)
        except SubwayError as exc:
            print(f"Error: {exc}", file=out)
            continue
        except Exception as exc:  # keep the long-running session alive
            print(f"Unexpected error while processing query: {exc}", file=out)
            continue

        print(report, file=out)
        if output_file:
            try:
                write_report(output_file, report)
                print(f"Result appended to {output_file}", file=out)
            except OSError as exc:
                print(f"Error: cannot write output file '{output_file}': {exc}", file=out)
    return 0


def main(argv=None, input_func=input):
    """CLI entry point.

    Returns:
        int: exit status code.
    """
    args = parse_args(argv)

    try:
        config = build_config(args)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    try:
        network = SubwayNetwork.from_file()
    except (DataLoadError, NetworkError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        problems = network.check_integrity()
        if not problems:
            print("Data integrity check passed.")
            return 0
        print(f"Data integrity check found {len(problems)} problem(s):")
        for problem in problems:
            print(f"  - {problem}")
        return 1

    unknown = [line for line in config.preferred_lines if line not in network.line_stations]
    if unknown:
        print(f"Warning: unknown line preference(s): {', '.join(unknown)}", file=sys.stderr)

    return run_interactive(network, config, args.format, args.output_file,
                           input_func=input_func)


if __name__ == "__main__":
    sys.exit(main())
