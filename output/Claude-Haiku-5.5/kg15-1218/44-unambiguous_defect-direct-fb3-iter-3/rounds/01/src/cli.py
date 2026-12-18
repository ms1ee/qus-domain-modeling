"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import difflib
import re
import sys

from data_loader import DATA_FILE_PATH, load_subway_data
from fare_calculator import Sum_money  # noqa: F401  (fare is computed in planner)
from network import SubwayNetwork
from pathfinding import VALID_MODES, MODE_SHORTEST_DISTANCE, PathfindingConfig
from planner import PathNotFoundError, plan_route
from report import format_json, format_text, write_report

# Accepted separators between starting and ending stations.
SEPARATOR_PATTERN = re.compile(r"\s*[;；,，]\s*")

HELP_TEXT = """Enter a query in the form:  Starting Station; Ending Station
Examples:  Xizhimen; Dongsi Shitiao
Commands:  help  - show this help
           quit  - leave the program (also: exit, q)"""


class InputFormatError(ValueError):
    """Raised when the query text does not match the expected format."""


class StationNotFoundError(ValueError):
    """Raised when a station name does not exist in the network."""


class LogicValidationError(ValueError):
    """Raised when a query is logically invalid (e.g. identical stations)."""


def parse_query(text):
    """Split a query string into (starting station, ending station).

    Raises:
        InputFormatError: If the text does not contain exactly two non-empty parts.
    """
    parts = SEPARATOR_PATTERN.split(text.strip())
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise InputFormatError(
            "Input format incorrect, please use 'Starting Station; Ending Station' format"
        )
    return parts[0], parts[1]


def _require_station(network, raw_name, label):
    """Return the official name of a station or raise StationNotFoundError."""
    canonical = network.resolve_station(raw_name)
    if canonical is None:
        suggestions = difflib.get_close_matches(raw_name.strip(), network.station_names(),
                                                n=3, cutoff=0.6)
        hint = f" Did you mean: {', '.join(suggestions)}?" if suggestions else ""
        raise StationNotFoundError(
            f"{label} station '{raw_name}' does not exist, please check the station name.{hint}"
        )
    return canonical


def process_query(network, text, config):
    """Validate a raw query string and compute its route result.

    Raises:
        InputFormatError, StationNotFoundError, LogicValidationError,
        PathNotFoundError, or ValueError for calculation problems.
    """
    start_raw, end_raw = parse_query(text)
    start = _require_station(network, start_raw, "Starting")
    end = _require_station(network, end_raw, "Ending")
    if start == end:
        raise LogicValidationError("Starting station cannot be the same as the ending station")
    return plan_route(network, start, end, config)


def render(result, fmt):
    """Render a route result in the requested format."""
    return format_json(result) if fmt == "json" else format_text(result)


def _non_negative_int(value):
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer: '{value}'") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("max_transfers must not be negative")
    return number


def build_parser():
    """Build the argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (shortest path + fare)."
    )
    parser.add_argument("--output_file", type=str, default=None,
                        help="write the latest query result to this file")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", type=str, default=None,
                        help="comma-separated preferred lines, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity checks and exit")
    return parser


def resolve_preferences(network, raw):
    """Resolve a comma-separated line preference string to official line names.

    Raises:
        ValueError: If a line name does not exist.
    """
    if not raw:
        return []
    resolved = []
    for item in raw.split(","):
        item = item.strip()
        if not item:
            continue
        canonical = network.resolve_line(item)
        if canonical is None:
            raise ValueError(f"line '{item}' does not exist in the network")
        resolved.append(canonical)
    return list(dict.fromkeys(resolved))


def run_data_check(network):
    """Print integrity check results. Returns 0 if no errors, otherwise 1."""
    report = network.check_integrity()
    print("Data integrity check")
    print("-" * 40)
    for message in report["errors"]:
        print(f"[ERROR]   {message}")
    for message in report["warnings"]:
        print(f"[WARNING] {message}")
    if not report["errors"] and not report["warnings"]:
        print("No issues found.")
    print("-" * 40)
    if report["errors"]:
        print(f"Check FAILED with {len(report['errors'])} error(s) and "
              f"{len(report['warnings'])} warning(s).")
        return 1
    print(f"Check passed with {len(report['warnings'])} warning(s).")
    return 0


def _emit(result, fmt, output_file):
    """Print a result and optionally save it to a file."""
    content = render(result, fmt)
    print(content)
    if output_file:
        try:
            write_report(content, output_file)
            print(f"Result saved to {output_file}")
        except OSError as exc:
            print(f"Error: could not write output file '{output_file}': {exc}", file=sys.stderr)


def run_interactive(network, config, fmt, output_file):
    """Run the continuous query loop. Returns the process exit code."""
    print("Beijing Subway Fare Calculator")
    print(HELP_TEXT)
    while True:
        try:
            text = input("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        command = text.strip().lower()
        if not command:
            continue
        if command in ("quit", "exit", "q"):
            break
        if command in ("help", "?"):
            print(HELP_TEXT)
            continue
        try:
            result = process_query(network, text, config)
        except InputFormatError as exc:
            print(f"Error: {exc}")
        except (StationNotFoundError, LogicValidationError) as exc:
            print(f"Error: {exc}")
        except PathNotFoundError as exc:
            print(f"Error: {exc}")
        except ValueError as exc:
            print(f"Error: {exc}")
        except Exception as exc:  # pragma: no cover - safety net for calculation failures
            print(f"Error: unexpected failure during path or fare calculation: {exc}")
        else:
            _emit(result, fmt, output_file)
    print("Goodbye.")
    return 0


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
        network = SubwayNetwork(data)
    except (OSError, ValueError, TypeError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_data_check(network)

    try:
        preferred = resolve_preferences(network, args.line_preference)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    try:
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                                   preferred_lines=preferred)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    return run_interactive(network, config, args.format, args.output_file)


if __name__ == "__main__":
    sys.exit(main())
