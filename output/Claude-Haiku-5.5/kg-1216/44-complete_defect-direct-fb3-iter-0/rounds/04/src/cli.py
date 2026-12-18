"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import sys

from data_checker import check_data_integrity
from data_loader import DataLoadError, load_subway_data
from network import SubwayNetwork
from path_report import build_summary, format_json, format_text
from pathfinding import PathfindingConfig, ShortestPath, VALID_MODES

EXIT_COMMANDS = ("quit", "exit", "q")
FORMAT_ERROR_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class QueryError(Exception):
    """Raised for user-facing query problems (format, unknown station, logic)."""


class CalculationError(Exception):
    """Raised when path or fare calculation fails unexpectedly."""


def parse_query(text):
    """Split a 'Starting Station; Ending Station' string into two raw names."""
    if text.count(";") != 1:
        raise QueryError(FORMAT_ERROR_MESSAGE)
    start, end = (part.strip() for part in text.split(";"))
    if not start or not end:
        raise QueryError(FORMAT_ERROR_MESSAGE)
    return start, end


def resolve_station(network, raw_name, label):
    """Standardize a station name or raise a QueryError if it does not exist."""
    name = network.standardize_station_name(raw_name)
    if name is None:
        raise QueryError(f"{label} station '{raw_name}' does not exist, please check the station name")
    return name


def parse_preferences(value, network):
    """Parse a comma-separated line preference string into canonical line names."""
    if not value:
        return []
    known = {line.casefold(): line for line in network.all_lines()}
    preferred = []
    for raw in value.split(","):
        raw = " ".join(raw.split())
        if not raw:
            continue
        canonical = known.get(raw.casefold())
        if canonical is None:
            print(f"Warning: line preference '{raw}' is not a known line and will be ignored")
            continue
        if canonical not in preferred:
            preferred.append(canonical)
    return preferred


def run_query(network, config, text):
    """Execute one query and return its summary dictionary.

    Raises:
        QueryError: For input or logic problems that the user can fix.
        CalculationError: For unexpected path or fare calculation failures.
    """
    raw_start, raw_end = parse_query(text)
    start = resolve_station(network, raw_start, "Starting")
    end = resolve_station(network, raw_end, "Ending")
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")

    try:
        shortest = ShortestPath(network.graph, network.number_of(start), config)
        target_no = network.number_of(end)
        if not shortest.has_path(target_no):
            raise QueryError(f"No route found from '{start}' to '{end}' under the current constraints")
    except QueryError:
        raise
    except Exception as exc:
        raise CalculationError(f"path calculation failed: {exc}") from exc

    try:
        return build_summary(network, start, end, shortest, config)
    except Exception as exc:
        raise CalculationError(f"fare or summary calculation failed: {exc}") from exc


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (Dijkstra-based route planner).")
    parser.add_argument("--output_file", default=None,
                        help="file to which query results are appended")
    parser.add_argument("--format", dest="output_format", choices=("text", "json"), default="text",
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. 'Line 1' (comma separated for several)")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser


def _emit(text, output_file):
    """Print text to the console and optionally append it to a file."""
    print(text)
    if output_file:
        try:
            with open(output_file, "a", encoding="utf-8") as handle:
                handle.write(text + "\n")
        except OSError as exc:
            print(f"Error: cannot write to output file '{output_file}': {exc}")


def interactive_loop(network, config, output_format, output_file):
    """Run the continuous query loop until the user quits or input ends."""
    print("Enter a query as 'Starting Station; Ending Station' (or 'quit' to exit).")
    while True:
        try:
            text = input("Query> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break
        try:
            summary = run_query(network, config, text)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except CalculationError as exc:
            print(f"Calculation error: {exc}")
            continue
        except Exception as exc:  # last-resort guard keeps the session alive
            print(f"Unexpected error: {exc}")
            continue
        output = format_json(summary) if output_format == "json" else format_text(summary)
        _emit(output, output_file)
    print("Goodbye.")


def main(argv=None):
    """Entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        data = load_subway_data()
    except DataLoadError as exc:
        print(f"Error: {exc}")
        return 1

    try:
        network = SubwayNetwork(data)
    except ValueError as exc:
        print(f"Error: invalid subway data: {exc}")
        return 1

    if args.check_data:
        report = check_data_integrity(data, network)
        print(report.format())
        return 0 if report.ok else 1

    preferred = parse_preferences(args.line_preference, network)
    try:
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                                   preferred_lines=preferred)
    except ValueError as exc:
        parser.error(str(exc))

    print("Beijing Subway Fare Calculation System")
    print(f"Mode: {config.mode}; max transfers: "
          f"{config.max_transfers if config.max_transfers is not None else 'unlimited'}; "
          f"line preference: {', '.join(preferred) if preferred else 'none'}")
    interactive_loop(network, config, args.output_format, args.output_file)
    return 0


if __name__ == "__main__":
    sys.exit(main())
