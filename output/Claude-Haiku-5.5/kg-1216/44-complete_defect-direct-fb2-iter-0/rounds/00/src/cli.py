"""Command-line interface for the Beijing Subway fare calculation system.

Supports:
  * Interactive, continuous queries in the "Starting Station; Ending Station" format.
  * Real-time input validation (format, station existence, logical checks).
  * Command-line options for output file, output format, path mode, transfer
    limit, line preference and data integrity checking.
"""

import argparse
import sys

from data_loader import DATA_FILE_PATH, load_subway_data
from subway_network import SubwayNetwork
from pathfinding import PathfindingConfig, VALID_MODES, MODE_SHORTEST_DISTANCE
from query_service import query_route, RouteQueryError
import report

INPUT_FORMAT_ERROR = (
    "Input format incorrect, please use 'Starting Station; Ending Station' format"
)
INPUT_SEPARATOR = ";"
EXIT_COMMANDS = ("quit", "exit", "q")


def parse_args(argv=None):
    """Parse command-line arguments.

    Args:
        argv: Optional list of argument strings (defaults to sys.argv[1:]).

    Returns:
        argparse.Namespace with the parsed options.
    """
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI)."
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="Export the latest query result to this file path.",
    )
    parser.add_argument(
        "--format",
        dest="format",
        choices=["text", "json"],
        default="text",
        help="Output format: 'text' (console) or 'json' (structured).",
    )
    parser.add_argument(
        "--mode",
        choices=list(VALID_MODES),
        default=MODE_SHORTEST_DISTANCE,
        help="Path query mode.",
    )
    parser.add_argument(
        "--max_transfers",
        type=int,
        default=None,
        help="Maximum number of transfers allowed.",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help="Preferred line(s), e.g. 'Line 1' (comma-separated for several).",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="Run the data integrity check and exit.",
    )
    args = parser.parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")
    return args


def parse_query_input(text):
    """Split a raw query line into (starting station, ending station).

    Args:
        text: Raw user input, e.g. "Pingguoyuan; Tiananmen East".

    Returns:
        Tuple (start, end) of stripped station name strings.

    Raises:
        ValueError: If the input is not in the 'Start; End' format.
    """
    parts = text.split(INPUT_SEPARATOR)
    if len(parts) != 2:
        raise ValueError(INPUT_FORMAT_ERROR)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise ValueError(INPUT_FORMAT_ERROR)
    return start, end


def build_config(args):
    """Create a PathfindingConfig from parsed command-line arguments."""
    preferred = []
    if args.line_preference:
        preferred = [p.strip() for p in args.line_preference.split(",") if p.strip()]
    return PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
    )


def run_check(network):
    """Run the data integrity check and print the result.

    Returns:
        0 if no issues were found, otherwise 1.
    """
    issues = network.check_integrity()
    if not issues:
        print("Data integrity check passed: no issues found.")
        return 0
    print(f"Data integrity check found {len(issues)} issue(s):")
    for issue in issues:
        print(f"  - {issue}")
    return 1


def handle_query(text, network, config, fmt, output_file):
    """Validate and execute one query, printing the report.

    Args:
        text: Raw user input line.
        network: SubwayNetwork instance.
        config: PathfindingConfig for the query.
        fmt: 'text' or 'json'.
        output_file: Optional file path to export the result to.

    Returns:
        True if the query succeeded, False otherwise.
    """
    try:
        start_raw, end_raw = parse_query_input(text)
    except ValueError as exc:
        print(exc)
        return False

    start = network.standardize_name(start_raw)
    if start is None:
        print(f"Starting station '{start_raw}' does not exist, please check the station name")
        return False
    end = network.standardize_name(end_raw)
    if end is None:
        print(f"Ending station '{end_raw}' does not exist, please check the station name")
        return False
    if start == end:
        print("Starting station cannot be the same as the ending station")
        return False

    try:
        result = query_route(network, start, end, config)
    except RouteQueryError as exc:
        print(f"Error: {exc}")
        return False
    except Exception as exc:  # defensive: never crash the interactive loop
        print(f"Unexpected error while processing query: {exc}")
        return False

    try:
        content = report.format_json(result) if fmt == "json" else report.format_text(result)
    except Exception as exc:
        print(f"Error while formatting report: {exc}")
        return False

    print(content)
    if output_file:
        try:
            report.write_report(content, output_file)
            print(f"Result written to {output_file}")
        except OSError as exc:
            print(f"Failed to write output file '{output_file}': {exc}")
            return False
    return True


def run_interactive(network, config, fmt, output_file):
    """Run the continuous query loop until the user quits.

    Returns:
        Process exit code (0).
    """
    print("Beijing Subway fare query system")
    print("Enter 'Starting Station; Ending Station' to query.")
    print("Type 'quit' (or 'exit') to leave.")
    while True:
        try:
            line = input("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.lower() in EXIT_COMMANDS:
            break
        handle_query(stripped, network, config, fmt, output_file)
    return 0


def main(argv=None):
    """Program entry point.

    Returns:
        Process exit code.
    """
    args = parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except (OSError, ValueError) as exc:
        print(f"Failed to load subway data: {exc}", file=sys.stderr)
        return 1

    try:
        network = SubwayNetwork(data)
    except (KeyError, TypeError, ValueError) as exc:
        print(f"Failed to build subway network: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_check(network)

    try:
        config = build_config(args)
    except ValueError as exc:
        print(f"Invalid configuration: {exc}", file=sys.stderr)
        return 1

    return run_interactive(network, config, args.format, args.output_file)


if __name__ == "__main__":
    sys.exit(main())
