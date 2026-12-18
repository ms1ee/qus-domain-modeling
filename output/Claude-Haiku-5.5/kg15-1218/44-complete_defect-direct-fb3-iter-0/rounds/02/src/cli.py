"""Command-line interface: argument parsing, input validation, query loop and export."""

import argparse
import sys

from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from data_manager import check_data_integrity
from path_report import ReportError, build_report, render
from pathfinding import MODES, PathfindingConfig, ShortestPath
from subway_network import NetworkError, build_network

SEPARATOR = ";"
EXIT_COMMANDS = ("quit", "exit", "q")


class QueryError(Exception):
    """Raised for invalid user input or query failures that should be shown to the user."""


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (shortest path + fare)."
    )
    parser.add_argument("--output_file", default=None,
                        help="Write the latest query result to this file.")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="Output format: text or json (default: text).")
    parser.add_argument("--mode", choices=list(MODES), default="shortest_distance",
                        help="Path query mode (default: shortest_distance).")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of allowed transfers.")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line(s), e.g. 'Line 1' or 'Line 1,Line 2'.")
    parser.add_argument("--check_data", action="store_true",
                        help="Run the data integrity check and exit.")
    args = parser.parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers cannot be negative")
    return args


def parse_line_preference(value) -> list:
    """Split a comma-separated line preference string into a list of line names."""
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def parse_query(text):
    """Split 'Starting Station; Ending Station' input into two raw names."""
    parts = text.split(SEPARATOR)
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise QueryError("Input format incorrect, please use 'Starting Station; Ending Station' format")
    return parts[0].strip(), parts[1].strip()


def validate_query(network, text):
    """Validate input text and return the official (start, end) station names."""
    start_raw, end_raw = parse_query(text)
    start = network.find_station(start_raw)
    if start is None:
        raise QueryError(f"Starting station '{start_raw}' does not exist, please check the station name")
    end = network.find_station(end_raw)
    if end is None:
        raise QueryError(f"Ending station '{end_raw}' does not exist, please check the station name")
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")
    return start, end


def build_config(args) -> PathfindingConfig:
    """Create a PathfindingConfig from parsed command-line arguments."""
    return PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=parse_line_preference(args.line_preference),
    )


def execute_query(network, start, end, config) -> dict:
    """Compute the optimal path and return its report.

    Raises:
        QueryError: If no route exists under the given constraints or the
            report cannot be produced.
    """
    path = ShortestPath(network.graph, network.station_number(start), config)
    target = network.station_number(end)
    if not path.has_path_to(target):
        message = f"No route found between '{start}' and '{end}'"
        if config.max_transfers is not None:
            message += f" within {config.max_transfers} transfer(s)"
        raise QueryError(message)
    try:
        return build_report(network, start, end, config, path)
    except ReportError as exc:
        raise QueryError(str(exc)) from exc


def save_output(content, output_file):
    """Write content to the output file, overwriting previous content."""
    with open(output_file, "w", encoding="utf-8") as handle:
        handle.write(content)
        if not content.endswith("\n"):
            handle.write("\n")


def run_interactive(network, args, input_func=input, output=print) -> int:
    """Run the continuous query loop until the user quits or input ends.

    Returns:
        Process exit code (0 on normal termination).
    """
    config = build_config(args)
    for line in config.preferred_lines:
        if network.find_station(line) is None and line not in network.all_lines():
            output(f"Warning: line preference '{line}' is not a known line")

    output("Beijing Subway fare calculator.")
    output("Enter 'Starting Station; Ending Station' to query, or 'quit' to exit.")
    while True:
        try:
            raw = input_func("> ")
        except EOFError:
            output("")
            break
        except KeyboardInterrupt:
            output("")
            break

        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break

        try:
            start, end = validate_query(network, text)
            report = execute_query(network, start, end, config)
            content = render(report, args.format)
        except QueryError as exc:
            output(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: never let one query terminate the session
            output(f"Error: unexpected failure during path calculation: {exc}")
            continue

        output(content)
        if args.output_file:
            try:
                save_output(content, args.output_file)
                output(f"Result saved to {args.output_file}")
            except OSError as exc:
                output(f"Error: cannot write output file: {exc}")
    return 0


def run(argv=None, input_func=input, output=print) -> int:
    """Application entry point. Returns the process exit code."""
    args = parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
        network = build_network(data)
    except (DataLoadError, NetworkError) as exc:
        print(f"Fatal error: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = check_data_integrity(network)
        output(report.format())
        return 0 if report.is_ok() else 1

    return run_interactive(network, args, input_func=input_func, output=output)
