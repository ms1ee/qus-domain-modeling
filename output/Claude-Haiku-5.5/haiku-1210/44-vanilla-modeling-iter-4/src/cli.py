"""Command-line interface: argument parsing, input validation and the query loop."""

import argparse
import json

from data_loader import DATA_FILE_PATH  # noqa: F401  (documented default data location)
from data_manager import DataManager
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES
from reporting import build_structured_report, export_report, render_report
from route_service import RouteError, RouteQuery, find_route

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_WORDS = ("q", "quit", "exit")


class QueryValidationError(ValueError):
    """Raised when user input fails validation."""


def _non_negative_int(text):
    """argparse type for non-negative integers."""
    try:
        value = int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: '{text}'") from exc
    if value < 0:
        raise argparse.ArgumentTypeError("value must be non-negative")
    return value


def parse_arguments(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        prog="beijing_subway_fare",
        description="Beijing Subway fare calculation system (interactive CLI).",
    )
    parser.add_argument("--output_file", default=None,
                        help="export query results to this file")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), e.g. 'Line 1' (comma-separated for several)")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser.parse_args(argv)


def parse_query_text(text):
    """Split 'Starting Station; Ending Station' input into two names.

    Raises:
        QueryValidationError: If the format is wrong.
    """
    if text.count(";") != 1:
        raise QueryValidationError(INPUT_FORMAT_MESSAGE)
    start, end = (part.strip() for part in text.split(";"))
    if not start or not end:
        raise QueryValidationError(INPUT_FORMAT_MESSAGE)
    return start, end


def parse_line_preference(text):
    """Split a comma-separated line preference string into a list of names."""
    if not text:
        return []
    return [part.strip() for part in text.split(",") if part.strip()]


def process_query(text, network, args, preferred_lines):
    """Validate a raw query string and compute its route.

    Returns:
        tuple(RouteQuery, Route)

    Raises:
        QueryValidationError: For format, existence or logical validation errors.
        RouteError: If no route can be computed.
    """
    start_raw, end_raw = parse_query_text(text)
    start = network.resolve_station_name(start_raw)
    if start is None:
        raise QueryValidationError(
            f"Starting station '{start_raw}' does not exist, please check the station name")
    end = network.resolve_station_name(end_raw)
    if end is None:
        raise QueryValidationError(
            f"Ending station '{end_raw}' does not exist, please check the station name")
    if start == end:
        raise QueryValidationError("Starting station cannot be the same as the ending station")

    query = RouteQuery(
        start=start,
        end=end,
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=list(preferred_lines),
    )
    route = find_route(network, query)
    return query, route


def run_session(manager, args, preferred_lines, input_func=input, output=print):
    """Run the continuous query loop until the user quits or input ends.

    Returns:
        int: Process exit code (0 on normal termination).
    """
    output("Beijing Subway Fare Calculation System")
    output("Enter 'Starting Station; Ending Station' (or 'q' to quit).")
    json_records = []

    while True:
        try:
            text = input_func("Query> ")
        except (EOFError, KeyboardInterrupt):
            output("")
            break
        text = text.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break

        try:
            query, route = process_query(text, manager.network, args, preferred_lines)
        except QueryValidationError as exc:
            output(f"Error: {exc}")
            continue
        except RouteError as exc:
            output(f"Path error: {exc}")
            continue
        except Exception as exc:  # fare or path calculation failure
            output(f"Calculation error: {exc}")
            continue

        try:
            content = render_report(query, route, args.format)
        except Exception as exc:
            output(f"Report generation error: {exc}")
            continue
        output(content)

        if args.output_file:
            try:
                if args.format == "json":
                    json_records.append(build_structured_report(query, route))
                    export_report(json.dumps(json_records, ensure_ascii=False, indent=2),
                                  args.output_file, append=False)
                else:
                    export_report(content, args.output_file, append=True)
                output(f"Result exported to {args.output_file}")
            except OSError as exc:
                output(f"Export error: cannot write '{args.output_file}': {exc}")

    output("Goodbye.")
    return 0


def main(argv=None, input_func=input, output=print):
    """CLI entry point.

    Returns:
        int: Exit code (0 success, 1 data/integrity failure, 2 usage error).
    """
    args = parse_arguments(argv)

    try:
        manager = DataManager()
    except (OSError, ValueError) as exc:
        output(f"Failed to load subway data: {exc}")
        return 1

    if args.check_data:
        issues = manager.check_integrity()
        if issues:
            output("Data integrity check FAILED:")
            for issue in issues:
                output(f"  - {issue}")
            return 1
        output("Data integrity check PASSED.")
        return 0

    preferred_lines = []
    for raw in parse_line_preference(args.line_preference):
        resolved = manager.network.resolve_line_name(raw)
        if resolved is None:
            output(f"Error: unknown line preference '{raw}'")
            return 2
        preferred_lines.append(resolved)

    return run_session(manager, args, preferred_lines, input_func=input_func, output=output)
