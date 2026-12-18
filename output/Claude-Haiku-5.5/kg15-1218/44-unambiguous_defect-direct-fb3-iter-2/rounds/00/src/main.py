"""Command-line interface for the Beijing Subway fare calculation system.

Usage examples:
    python -m src
    python -m src --mode least_transfer --format json
    python -m src --max_transfers 1 --line_preference "Line 1,Line 2"
    python -m src --output_file result.txt
    python -m src --check_data
"""

import argparse
import re
import sys

from .data_loader import DATA_FILE_PATH, load_subway_data
from .data_manager import SubwayNetwork, check_data_integrity
from .fare_calculator import Sum_money  # noqa: F401  (fare module used through report)
from .pathfinding import VALID_MODES, PathfindingConfig, ShortestPath
from .report import build_result, format_json, format_text

SEPARATOR_PATTERN = re.compile(r"[;；,，]")
EXIT_COMMANDS = {"q", "quit", "exit"}
FORMAT_CHOICES = ("text", "json")


class QueryInputError(ValueError):
    """Raised when user input is malformed or refers to invalid stations."""


class PathCalculationError(RuntimeError):
    """Raised when the path computation fails unexpectedly."""


class FareCalculationError(RuntimeError):
    """Raised when fare or summary calculation fails."""


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation and route query system."
    )
    parser.add_argument(
        "--output_file", default=None,
        help="Export query results to this file.",
    )
    parser.add_argument(
        "--format", choices=FORMAT_CHOICES, default="text",
        help="Output format: text or json (default: text).",
    )
    parser.add_argument(
        "--mode", choices=list(VALID_MODES), default="shortest_distance",
        help="Path query mode (default: shortest_distance).",
    )
    parser.add_argument(
        "--max_transfers", type=int, default=None,
        help="Maximum number of transfers allowed.",
    )
    parser.add_argument(
        "--line_preference", default=None,
        help="Preferred line(s), comma separated, e.g. 'Line 1' or 'Line 1,Line 2'.",
    )
    parser.add_argument(
        "--check_data", action="store_true",
        help="Run the data integrity check and exit.",
    )
    args = parser.parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")
    return args


def parse_line_preference(value):
    """Convert the --line_preference argument into a list of line names."""
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def parse_query(text):
    """Split 'Starting Station; Ending Station' input into two raw names.

    Raises:
        QueryInputError: If the input does not contain exactly two names.
    """
    parts = [part.strip() for part in SEPARATOR_PATTERN.split(text)]
    if len(parts) != 2 or not all(parts):
        raise QueryInputError(
            "Input format incorrect, please use 'Starting Station; Ending Station' format"
        )
    return parts[0], parts[1]


def resolve_stations(network, start_raw, end_raw):
    """Standardise and validate the two station names.

    Returns:
        tuple[str, str]: Official start and end station names.

    Raises:
        QueryInputError: If a station does not exist or start equals end.
    """
    start = network.standardize_name(start_raw)
    if start is None:
        raise QueryInputError(
            f"Starting station '{start_raw}' does not exist, please check the station name"
        )
    end = network.standardize_name(end_raw)
    if end is None:
        raise QueryInputError(
            f"Ending station '{end_raw}' does not exist, please check the station name"
        )
    if start == end:
        raise QueryInputError("Starting station cannot be the same as the ending station")
    return start, end


def run_query(network, start, end, config):
    """Compute the route and build the result.

    Returns:
        dict or None: The result, or None if no route satisfies the constraints.

    Raises:
        PathCalculationError: On unexpected path computation failure.
        FareCalculationError: On unexpected fare calculation failure.
    """
    try:
        source = network.get_number(start)
        target = network.get_number(end)
        shortest = ShortestPath(network.graph, source, config)
        if not shortest.has_path_to(target):
            return None
        numbers, edges = shortest.path_with_edges(target)
        names = [network.number_to_name[number] for number in numbers]
        transfers = shortest.get_transfer_count(target)
    except (KeyError, ValueError, IndexError) as exc:
        raise PathCalculationError(f"path calculation failed: {exc}") from exc

    try:
        return build_result(start, end, config, names, edges, transfers)
    except (TypeError, ValueError, ArithmeticError) as exc:
        raise FareCalculationError(f"fare calculation failed: {exc}") from exc


def render(result, output_format):
    """Render a result in the requested format."""
    if output_format == "json":
        return format_json(result)
    return format_text(result)


def save_output(path, content, first_write):
    """Write content to the output file. The first write truncates the file."""
    mode = "w" if first_write else "a"
    with open(path, mode, encoding="utf-8") as fh:
        fh.write(content)
        fh.write("\n")


def interactive_loop(network, config, output_format, output_file=None,
                     input_func=input, out=None):
    """Run the continuous query loop until the user quits.

    Returns:
        int: Process exit code.
    """
    out = out if out is not None else sys.stdout
    file_started = False

    print("Beijing Subway Fare Calculator", file=out)
    print("Enter 'Starting Station; Ending Station' (or 'q' to quit).", file=out)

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
            start_raw, end_raw = parse_query(text)
            start, end = resolve_stations(network, start_raw, end_raw)
        except QueryInputError as exc:
            print(f"Error: {exc}", file=out)
            continue

        try:
            result = run_query(network, start, end, config)
        except PathCalculationError as exc:
            print(f"Error: {exc}", file=out)
            continue
        except FareCalculationError as exc:
            print(f"Error: {exc}", file=out)
            continue

        if result is None:
            print(
                f"No route found between '{start}' and '{end}' under the current settings.",
                file=out,
            )
            continue

        try:
            rendered = render(result, output_format)
        except (TypeError, ValueError) as exc:
            print(f"Error: failed to render result: {exc}", file=out)
            continue

        print(rendered, file=out)

        if output_file:
            try:
                save_output(output_file, rendered, first_write=not file_started)
                file_started = True
                print(f"Result saved to {output_file}", file=out)
            except OSError as exc:
                print(f"Error: could not write output file: {exc}", file=out)

    print("Goodbye.", file=out)
    return 0


def run_integrity_check(data, out=None):
    """Print the data integrity report and return an exit code."""
    out = out if out is not None else sys.stdout
    report = check_data_integrity(data)
    print("Data integrity check", file=out)
    print(f"  Stations:    {report['station_count']}", file=out)
    print(f"  Connections: {report['connection_count']}", file=out)
    print(f"  Lines:       {report['line_count']}", file=out)
    for error in report["errors"]:
        print(f"  [ERROR] {error}", file=out)
    for warning in report["warnings"]:
        print(f"  [WARN]  {warning}", file=out)
    if not report["errors"] and not report["warnings"]:
        print("  No issues found.", file=out)
    print("Result: " + ("FAILED" if report["errors"] else "PASSED"), file=out)
    return 1 if report["errors"] else 0


def main(argv=None):
    """Entry point for the CLI. Returns the process exit code."""
    args = parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except (OSError, ValueError) as exc:
        print(f"Error: could not load subway data from '{DATA_FILE_PATH}': {exc}")
        return 1

    if args.check_data:
        return run_integrity_check(data)

    try:
        network = SubwayNetwork(data)
    except (KeyError, TypeError, ValueError) as exc:
        print(f"Error: invalid subway data: {exc}")
        return 1

    preferred = parse_line_preference(args.line_preference)
    known_lines = set(network.all_lines())
    for line in preferred:
        if line not in known_lines:
            print(f"Warning: line preference '{line}' is not a known line.")

    config = PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
    )
    try:
        config.validate()
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1

    print(
        f"Loaded {len(network.station_names())} stations and "
        f"{len(network.data['connections'])} connections."
    )
    return interactive_loop(
        network,
        config,
        output_format=args.format,
        output_file=args.output_file,
    )


if __name__ == "__main__":
    sys.exit(main())
