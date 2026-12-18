"""
Command-line interface for the Beijing Subway fare calculation system.

Supports one-shot configuration through command-line arguments and an
interactive loop that keeps accepting "Starting Station; Ending Station"
queries until the user quits.
"""

import argparse
import re
import sys

try:
    from .data_loader import DATA_FILE_PATH
    from .integrity import run_integrity_check
    from .path_report import build_route_summary, format_json, format_text
    from .pathfinding import VALID_MODES, PathfindingConfig, ShortestPath
    from .subway_network import SubwayNetwork
except ImportError:  # imported as a top-level module (src/ on sys.path)
    from data_loader import DATA_FILE_PATH
    from integrity import run_integrity_check
    from path_report import build_route_summary, format_json, format_text
    from pathfinding import VALID_MODES, PathfindingConfig, ShortestPath
    from subway_network import SubwayNetwork

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
QUIT_COMMANDS = {"quit", "exit", "q"}
# Accepts ';' or ',' (ASCII and full-width) as the separator.
SEPARATOR_PATTERN = re.compile(r"[;,\uff1b\uff0c]")


class QueryError(Exception):
    """Raised for any user-facing query error (input, station or path problems)."""


def parse_query_input(text):
    """Split a query line into (starting station, ending station).

    Raises:
        QueryError: If the input does not contain exactly two non-empty parts.
    """
    if text is None:
        raise QueryError(INPUT_FORMAT_MESSAGE)
    parts = SEPARATOR_PATTERN.split(text.strip())
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise QueryError(INPUT_FORMAT_MESSAGE)
    return parts[0].strip(), parts[1].strip()


def resolve_station(network, raw, role):
    """Resolve user input to an official station name.

    Unknown names are matched to the nearest official station; if no
    reasonable match exists a 'does not exist' error is raised.

    Args:
        network: The subway network.
        raw: The user-entered station name.
        role: "Starting" or "Ending" (used in messages).
    """
    official = network.official_name(raw)
    if official is not None:
        return official
    nearest = network.nearest_station(raw)
    if nearest is None:
        raise QueryError(f"{role} station '{raw}' does not exist, please check the station name")
    print(f"Note: {role.lower()} station '{raw}' is not an exact match, using nearest station '{nearest}'.",
          file=sys.stderr)
    return nearest


def run_query(network, text, config, fmt):
    """Execute one query and return the rendered result.

    Args:
        network: The subway network.
        text: Raw query text "Starting Station; Ending Station".
        config: PathfindingConfig for the query.
        fmt: "text" or "json".

    Raises:
        QueryError: On any validation, path or fare calculation problem.
    """
    start_raw, end_raw = parse_query_input(text)
    start = resolve_station(network, start_raw, "Starting")
    end = resolve_station(network, end_raw, "Ending")
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")

    try:
        source_number = network.number_of(start)
        target_number = network.number_of(end)
        shortest = ShortestPath(network.graph, source_number, config)
        if not shortest.has_path(target_number):
            raise QueryError(f"No route found from '{start}' to '{end}' under the current settings")
        numbers, edges = shortest.path_with_edges(target_number)
    except QueryError:
        raise
    except Exception as exc:  # defensive: path calculation must never crash the CLI
        raise QueryError(f"Path calculation failed: {exc}") from exc

    try:
        summary = build_route_summary(network, start, end, config, numbers, edges)
    except Exception as exc:  # defensive: fare/report errors are reported gracefully
        raise QueryError(f"Fare calculation failed: {exc}") from exc

    if fmt == "json":
        return format_json(summary)
    return format_text(summary)


def parse_preferred_lines(value):
    """Convert the --line_preference value (comma separated) into a list."""
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def write_output(path, content):
    """Append query output to the given file."""
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(content + "\n\n")


def interactive_loop(network, config, fmt, output_file, input_func=input):
    """Run the continuous query loop until the user quits.

    Returns:
        int: Process exit code (0 on normal exit).
    """
    print("Beijing Subway Fare Calculation System")
    print("Enter queries as 'Starting Station; Ending Station'. Type 'quit' to exit.")

    while True:
        try:
            line = input_func("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if line is None:
            break
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.lower() in QUIT_COMMANDS:
            break

        try:
            result = run_query(network, stripped, config, fmt)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue

        print(result)
        if output_file:
            try:
                write_output(output_file, result)
            except OSError as exc:
                print(f"Warning: could not write to output file '{output_file}': {exc}", file=sys.stderr)

    print("Goodbye.")
    return 0


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(description="Beijing Subway fare calculation system")
    parser.add_argument("--output_file", default=None,
                        help="Append query results to this file")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="Output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default="shortest_distance",
                        help="Path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line(s), e.g. 'Line 1' (comma separated for several)")
    parser.add_argument("--check_data", action="store_true",
                        help="Run data integrity check and exit")
    return parser


def main(argv=None):
    """CLI entry point.

    Returns:
        int: Process exit code.
    """
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be non-negative")

    try:
        network = SubwayNetwork.from_file(DATA_FILE_PATH)
    except (OSError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = run_integrity_check(network)
        print(report.format())
        return 0 if report.ok else 1

    preferred = parse_preferred_lines(args.line_preference)
    known_lines = set(network.all_lines())
    for line in preferred:
        if line not in known_lines:
            print(f"Warning: line preference '{line}' is not a known line", file=sys.stderr)

    try:
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                                   preferred_lines=preferred)
    except ValueError as exc:
        parser.error(str(exc))
        return 2

    return interactive_loop(network, config, args.format, args.output_file)
