"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import sys

try:
    from data_loader import DATA_FILE_PATH, DataLoadError
    from data_manager import SubwayDataManager, format_integrity_report
    from fare_calculator import FareCalculationError
    from pathfinding import (
        MODES,
        MODE_SHORTEST_DISTANCE,
        PathfindingConfig,
        PathNotFoundError,
        ShortestPath,
    )
    from visualizer import (
        build_path_summary,
        export_report,
        format_json_report,
        format_text_report,
    )
except ImportError:  # imported as part of the 'src' package
    from src.data_loader import DATA_FILE_PATH, DataLoadError
    from src.data_manager import SubwayDataManager, format_integrity_report
    from src.fare_calculator import FareCalculationError
    from src.pathfinding import (
        MODES,
        MODE_SHORTEST_DISTANCE,
        PathfindingConfig,
        PathNotFoundError,
        ShortestPath,
    )
    from src.visualizer import (
        build_path_summary,
        export_report,
        format_json_report,
        format_text_report,
    )

PROMPT = "Enter 'Starting Station; Ending Station' (or 'quit' to exit): "
EXIT_WORDS = {"quit", "exit", "q"}


class QueryError(Exception):
    """Base class for user-facing query errors."""


class InputFormatError(QueryError):
    """Raised when the input is not in 'Starting Station; Ending Station' form."""


class StationNotFoundError(QueryError):
    """Raised when a station name does not exist in the dataset."""


class LogicalQueryError(QueryError):
    """Raised when a logically invalid query is entered."""


def parse_query(text):
    """Split 'Starting Station; Ending Station' into two raw names.

    Raises:
        InputFormatError: If the format is wrong.
    """
    message = "Input format incorrect, please use 'Starting Station; Ending Station' format"
    if ";" not in text:
        raise InputFormatError(message)
    parts = text.split(";")
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise InputFormatError(message)
    return parts[0].strip(), parts[1].strip()


def resolve_endpoint(manager, name, label):
    """Standardize a station name against the official dataset names."""
    canonical = manager.resolve_station(name)
    if canonical is None:
        message = f"{label} station '{name}' does not exist, please check the station name"
        suggestions = manager.suggest_stations(name)
        if suggestions:
            message += ". Did you mean: " + ", ".join(suggestions) + "?"
        raise StationNotFoundError(message)
    return canonical


def validate_query(manager, text):
    """Parse and validate a query string; return canonical (start, end)."""
    raw_start, raw_end = parse_query(text)
    start = resolve_endpoint(manager, raw_start, "Starting")
    end = resolve_endpoint(manager, raw_end, "Ending")
    if start == end:
        raise LogicalQueryError("Starting station cannot be the same as the ending station")
    return start, end


def parse_line_preference(value):
    """Turn a comma-separated string of line names into a list."""
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def run_query(manager, start, end, config):
    """Compute the route between two canonical stations and summarize it.

    Raises:
        PathNotFoundError: If no route satisfies the constraints.
        FareCalculationError: If the fare cannot be computed.
    """
    source = manager.get_station_number(start)
    target = manager.get_station_number(end)
    finder = ShortestPath(manager.graph, source, config)
    try:
        nodes, edges = finder.path_with_edges(target)
    except PathNotFoundError as exc:
        raise PathNotFoundError(
            f"No route found from '{start}' to '{end}' under the current settings"
        ) from exc
    names = [manager.number_to_station[n] for n in nodes]
    query = {
        "start": start,
        "end": end,
        "mode": config.mode,
        "max_transfers": config.max_transfers,
        "line_preference": list(config.preferred_lines),
    }
    return build_path_summary(names, edges, config, query)


def build_parser():
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI)."
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", dest="format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(MODES), default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), e.g. 'Line 1' or 'Line 1,Line 2'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser


def main(argv=None):
    """Entry point. Returns a process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        manager = SubwayDataManager(path=DATA_FILE_PATH)
    except (DataLoadError, KeyError, TypeError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = manager.check_integrity()
        print(format_integrity_report(report))
        return 0 if report.ok else 1

    config = PathfindingConfig()
    config.mode = args.mode
    config.max_transfers = args.max_transfers
    config.preferred_lines = parse_line_preference(args.line_preference)
    try:
        config.validate()
    except ValueError as exc:
        parser.error(str(exc))

    known_lines = manager.lines()
    for line in config.preferred_lines:
        if line not in known_lines:
            print(f"Warning: line '{line}' is not present in the dataset")

    print("Beijing Subway Fare Calculation System")
    print("Type 'quit' to exit.")
    while True:
        try:
            text = input(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = text.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break

        try:
            start, end = validate_query(manager, text)
            summary = run_query(manager, start, end, config)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except PathNotFoundError as exc:
            print(f"Error: {exc}")
            continue
        except FareCalculationError as exc:
            print(f"Fare calculation error: {exc}")
            continue
        except Exception as exc:  # defensive: keep the CLI running
            print(f"Error: unexpected failure during path calculation: {exc}")
            continue

        output = format_json_report(summary) if args.format == "json" else format_text_report(summary)
        print(output)

        if args.output_file:
            try:
                export_report(output + "\n", args.output_file, append=True)
                print(f"Results appended to {args.output_file}")
            except OSError as exc:
                print(f"Error: cannot write output file: {exc}")

    print("Goodbye.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
