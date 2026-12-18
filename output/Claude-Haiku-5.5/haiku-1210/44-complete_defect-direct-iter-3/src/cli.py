"""
Command-line interface for the Beijing Subway fare calculation system.

Supports:
  - interactive continuous queries in the "Starting Station; Ending Station" format
  - command-line options: --output_file, --format, --mode, --max_transfers,
    --line_preference, --check_data
  - input validation, station name standardization and multi-level error handling
"""

import argparse
import sys

from data_loader import DATA_FILE_PATH, load_subway_data
from models import build_network
from pathfinding import PathfindingConfig, ShortestPath
from path_report import PathReport
from data_manager import check_integrity

PROMPT = "Enter 'Starting Station; Ending Station' (or 'quit' to exit): "
EXIT_WORDS = ("quit", "exit", "q")


class QueryError(Exception):
    """Raised for user-facing query errors (validation, no route, etc.)."""


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation and route query system."
    )
    parser.add_argument("--output_file", default=None,
                        help="Append query results to this file. With --format json "
                             "each result is written as one JSON line.")
    parser.add_argument("--format", dest="format", choices=("text", "json"), default="text",
                        help="Output format (default: text).")
    parser.add_argument("--mode", choices=PathfindingConfig.MODES, default="shortest_distance",
                        help="Path query mode (default: shortest_distance).")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of transfers allowed.")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line name, e.g. 'Line 1'.")
    parser.add_argument("--check_data", action="store_true",
                        help="Run data integrity checks and exit.")
    return parser.parse_args(argv)


def parse_query(text):
    """
    Split a query of the form 'Starting Station; Ending Station'.

    Returns:
        (start, end) as stripped strings.

    Raises:
        QueryError: If the format is incorrect.
    """
    if text.count(";") != 1:
        raise QueryError("Input format incorrect, please use 'Starting Station; Ending Station' format")
    start, end = (part.strip() for part in text.split(";"))
    if not start or not end:
        raise QueryError("Input format incorrect, please use 'Starting Station; Ending Station' format")
    return start, end


def resolve_station(network, raw, role):
    """Standardize a station name or raise QueryError with suggestions."""
    name = network.resolve_name(raw)
    if name is None:
        message = f"{role} station '{raw}' does not exist, please check the station name"
        suggestions = network.suggest(raw)
        if suggestions:
            message += f". Did you mean: {', '.join(suggestions)}?"
        raise QueryError(message)
    return name


def run_query(network, start_raw, end_raw, config):
    """
    Validate the query, compute the optimal route and build the report.

    Returns:
        PathReport

    Raises:
        QueryError: On any validation, routing or calculation failure.
    """
    start = resolve_station(network, start_raw, "Starting")
    end = resolve_station(network, end_raw, "Ending")
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")

    try:
        source = network.number_of(start)
        target = network.number_of(end)
        searcher = ShortestPath(network.graph, source, config)
        if not searcher.has_path_to(target):
            raise QueryError(f"No route found from '{start}' to '{end}'")
        stations, edges = searcher.path_with_edges(target)
        transfers = searcher.get_transfer_count(target)
    except QueryError:
        raise
    except Exception as exc:
        raise QueryError(f"Path calculation failed: {exc}") from exc

    try:
        return PathReport.from_path(network, config, stations, edges, transfers)
    except Exception as exc:
        raise QueryError(f"Fare calculation failed: {exc}") from exc


def render_report(report, fmt):
    """Render a report as text or JSON (indented)."""
    if fmt == "json":
        return report.to_json(indent=2)
    return report.to_text()


def append_to_file(path, report, fmt):
    """Append a report to an output file (JSON Lines for json format)."""
    if fmt == "json":
        content = report.to_json(indent=None)
    else:
        content = report.to_text()
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(content + "\n")


def run_interactive(network, config, args, input_func=input, out=None):
    """
    Run the continuous query loop until the user quits.

    Args:
        network: models.SubwayNetwork.
        config: pathfinding.PathfindingConfig for all queries.
        args: Parsed command-line arguments (format and output_file used).
        input_func: Callable used to read user input (injectable for testing).
        out: Output stream, defaults to sys.stdout.

    Returns:
        int: Number of successful queries.
    """
    out = out if out is not None else sys.stdout
    successes = 0
    while True:
        try:
            raw = input_func(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print(file=out)
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break
        try:
            start_raw, end_raw = parse_query(text)
            report = run_query(network, start_raw, end_raw, config)
            rendered = render_report(report, args.format)
        except QueryError as exc:
            print(f"Error: {exc}", file=out)
            continue
        except Exception as exc:  # last-resort guard to keep the session alive
            print(f"Unexpected error while processing query: {exc}", file=out)
            continue

        print(rendered, file=out)
        successes += 1

        if args.output_file:
            try:
                append_to_file(args.output_file, report, args.format)
                print(f"Result appended to {args.output_file}", file=out)
            except OSError as exc:
                print(f"Error: could not write output file: {exc}", file=out)
    return successes


def main(argv=None):
    """
    Entry point for the CLI.

    Returns:
        int: Process exit code.
    """
    args = parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except (OSError, ValueError) as exc:
        print(f"Error: could not load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = check_integrity(data)
        print(report.format())
        return 0 if report.ok else 1

    try:
        network = build_network(data)
    except (KeyError, TypeError, ValueError) as exc:
        print(f"Error: invalid subway data: {exc}", file=sys.stderr)
        return 1

    if args.line_preference is not None and args.line_preference not in network.all_lines():
        print(f"Error: unknown line preference '{args.line_preference}'. "
              f"Known lines: {', '.join(network.all_lines())}", file=sys.stderr)
        return 2

    preferred = [args.line_preference] if args.line_preference else []
    try:
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                                   preferred_lines=preferred)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    print("Beijing Subway fare calculator. Type 'quit' to exit.")
    run_interactive(network, config, args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
