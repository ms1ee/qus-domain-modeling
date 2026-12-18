"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import difflib
import sys

from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from data_manager import check_data_integrity, format_integrity_report
from fare_calculator import FareCalculationError
from network import SubwayNetwork
from path_report import build_route_report, export_report, format_json, format_text
from pathfinding import VALID_MODES, PathfindingConfig, ShortestPath

INPUT_FORMAT_HINT = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_WORDS = {"q", "quit", "exit"}


class QueryInputError(Exception):
    """Raised for invalid user input (format, unknown station, same stations)."""


class PathNotFoundError(Exception):
    """Raised when no route exists under the current constraints."""


class PathCalculationError(Exception):
    """Raised when the path algorithm fails unexpectedly."""


def build_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (interactive CLI)."
    )
    parser.add_argument(
        "--output_file",
        help="append query results to this file (JSON results are written as JSON Lines)",
    )
    parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="output format: text or json (default: text)",
    )
    parser.add_argument(
        "--mode",
        choices=list(VALID_MODES),
        default="shortest_distance",
        help="path query mode (default: shortest_distance)",
    )
    parser.add_argument(
        "--max_transfers",
        type=int,
        default=None,
        help="maximum number of allowed transfers (default: unlimited)",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help='preferred line(s), e.g. "Line 1" or comma-separated list',
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="run data integrity check and exit",
    )
    return parser


def parse_query_text(text):
    """Split 'Starting Station; Ending Station' into two raw names."""
    parts = text.split(";")
    if len(parts) != 2:
        raise QueryInputError(INPUT_FORMAT_HINT)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise QueryInputError(INPUT_FORMAT_HINT)
    return start, end


def resolve_station(network, raw, role):
    """Standardize a station name or raise a helpful error."""
    name = network.standardize_station_name(raw)
    if name is None:
        message = f"{role} station '{raw.strip()}' does not exist, please check the station name"
        suggestions = difflib.get_close_matches(raw.strip(), network.station_names(), n=3, cutoff=0.6)
        if suggestions:
            message += f" (did you mean: {', '.join(suggestions)}?)"
        raise QueryInputError(message)
    return name


def build_config(args, network):
    """Create a PathfindingConfig from the command-line arguments."""
    preferred = []
    if args.line_preference:
        for raw in args.line_preference.split(","):
            if not raw.strip():
                continue
            line = network.canonical_line(raw)
            if line is None:
                raise QueryInputError(f"line '{raw.strip()}' does not exist in the subway data")
            if line not in preferred:
                preferred.append(line)
    return PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
    )


def process_query(network, text, config):
    """Validate a query string, compute the route and build its report.

    Raises:
        QueryInputError, PathNotFoundError, PathCalculationError,
        FareCalculationError: On the corresponding failure.
    """
    start_raw, end_raw = parse_query_text(text)
    start = resolve_station(network, start_raw, "Starting")
    end = resolve_station(network, end_raw, "Ending")
    if start == end:
        raise QueryInputError("Starting station cannot be the same as the ending station")

    start_num = network.number_of(start)
    end_num = network.number_of(end)
    try:
        shortest = ShortestPath(network.graph, start_num, config)
        if not shortest.has_path_to(end_num):
            raise PathNotFoundError(
                f"no route found from '{start}' to '{end}' under the current constraints"
            )
        nodes, edges = shortest.path_with_edges(end_num)
    except PathNotFoundError:
        raise
    except (ValueError, KeyError, IndexError) as exc:
        raise PathCalculationError(f"path calculation failed: {exc}") from exc

    query = {
        "start": start,
        "end": end,
        "mode": config.mode,
        "max_transfers": config.max_transfers,
        "line_preference": list(config.preferred_lines),
    }
    return build_route_report(network, query, nodes, edges)


def _print_error(message):
    print(f"Error: {message}")


def main(argv=None):
    """Run the CLI. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        result = check_data_integrity(data)
        print(format_integrity_report(result))
        return 0 if result["ok"] else 1

    if args.max_transfers is not None and args.max_transfers < 0:
        print("Error: --max_transfers must not be negative", file=sys.stderr)
        return 2

    try:
        network = SubwayNetwork(data)
    except Exception as exc:  # defensive: network construction failure
        print(f"Error: failed to build subway network: {exc}", file=sys.stderr)
        return 1

    try:
        config = build_config(args, network)
    except (QueryInputError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    print("Beijing Subway fare calculator")
    print("Enter a route as 'Starting Station; Ending Station' (or 'q' to quit).")

    while True:
        try:
            raw = input("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break

        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break

        try:
            report = process_query(network, text, config)
        except QueryInputError as exc:
            _print_error(str(exc))
            continue
        except PathNotFoundError as exc:
            _print_error(str(exc))
            continue
        except PathCalculationError as exc:
            _print_error(str(exc))
            continue
        except FareCalculationError as exc:
            _print_error(str(exc))
            continue

        if args.format == "json":
            rendered = format_json(report, indent=2)
        else:
            rendered = format_text(report)
        print(rendered)

        if args.output_file:
            try:
                if args.format == "json":
                    export_report(format_json(report, indent=None), args.output_file)
                else:
                    export_report(rendered, args.output_file)
            except OSError as exc:
                _print_error(f"cannot write output file '{args.output_file}': {exc}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
