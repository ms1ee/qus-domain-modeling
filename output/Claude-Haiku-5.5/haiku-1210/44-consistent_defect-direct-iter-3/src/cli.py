"""Command-line interface for the Beijing Subway fare calculation system.

Supports interactive continuous queries, input validation, command-line
configuration, report export and the ``--check_data`` integrity check.
"""
import argparse
import re
import sys

from fare_calculator import Sum_money  # noqa: F401  (fare is computed inside path_report)
from path_report import make_report_data, render_json_report, render_text_report, write_report
from pathfinding import MODES, PathfindingConfig, find_path
from subway_network import DataLoadError, SubwayNetwork
from models import line_key

INPUT_HINT = "Starting Station; Ending Station"
SEPARATOR_PATTERN = re.compile(r"[;\uff1b,\uff0c]")  # ';', full-width ';', ',', full-width ','
EXIT_WORDS = ("q", "quit", "exit")


class InputFormatError(ValueError):
    """Raised when the user input does not follow the expected query format."""


class QueryError(Exception):
    """Raised when a query cannot be answered; the message is shown to the user."""


def parse_query(text):
    """Split a raw query line into (starting station, ending station).

    Raises InputFormatError when the text does not contain exactly two
    non-empty parts separated by a separator character.
    """
    parts = SEPARATOR_PATTERN.split(text.strip())
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise InputFormatError(
            f"Input format incorrect, please use '{INPUT_HINT}' format"
        )
    return parts[0].strip(), parts[1].strip()


def _non_negative_int(value):
    """argparse type: accept non-negative integers only."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer: {value!r}") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value must be >= 0")
    return number


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (command line)."
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="Export query results to this file (appended after each query).",
    )
    parser.add_argument(
        "--format",
        dest="fmt",
        choices=("text", "json"),
        default="text",
        help="Output format: 'text' or 'json' (default: text).",
    )
    parser.add_argument(
        "--mode",
        choices=MODES,
        default="shortest_distance",
        help="Path query mode (default: shortest_distance).",
    )
    parser.add_argument(
        "--max_transfers",
        type=_non_negative_int,
        default=None,
        help="Maximum number of transfers allowed.",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help="Preferred line(s), e.g. 'Line 1' (comma separated for several).",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="Run the data integrity check and exit.",
    )
    return parser


def build_config(args):
    """Build a PathfindingConfig from parsed command-line arguments."""
    preferred = []
    if args.line_preference:
        preferred = [item.strip() for item in args.line_preference.split(",") if item.strip()]
    return PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
    )


def run_query(network, config, start_raw, end_raw, notices):
    """Resolve the stations, compute the path and build the report data.

    Notices about station name matching are appended to ``notices``.
    Raises QueryError with a user-facing message on failure.
    """
    try:
        start = network.resolve_station(start_raw)
        end = network.resolve_station(end_raw)
    except ValueError as exc:
        raise QueryError(str(exc)) from exc

    if start != start_raw.strip():
        notices.append(f"Starting station '{start_raw.strip()}' matched to nearest station '{start}'.")
    if end != end_raw.strip():
        notices.append(f"Ending station '{end_raw.strip()}' matched to nearest station '{end}'.")

    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station.")

    source = network.station_to_number[start]
    target = network.station_to_number[end]

    try:
        result = find_path(network.graph, source, target, config)
    except Exception as exc:  # pathfinding must never crash the CLI
        raise QueryError(f"Path calculation failed: {exc}") from exc

    if result is None:
        if config.max_transfers is not None:
            raise QueryError(
                f"No route found between '{start}' and '{end}' within "
                f"{config.max_transfers} transfer(s)."
            )
        raise QueryError(f"No route found between '{start}' and '{end}'.")

    query = {
        "start": start,
        "end": end,
        "mode": config.mode,
        "max_transfers": config.max_transfers,
        "line_preference": list(config.preferred_lines),
    }
    try:
        return make_report_data(query, network.graph, result)
    except Exception as exc:
        raise QueryError(f"Fare calculation failed: {exc}") from exc


def interactive_loop(network, config, fmt, output_file, input_func=input, output=print):
    """Run continuous queries until the user quits or input ends."""
    prompt = f"\nEnter query as '{INPUT_HINT}' (or 'q' to quit): "
    while True:
        try:
            raw = input_func(prompt)
        except (EOFError, KeyboardInterrupt):
            output("")
            break

        text = raw.strip()
        if text.lower() in EXIT_WORDS:
            break
        if not text:
            continue

        try:
            start_raw, end_raw = parse_query(text)
        except InputFormatError as exc:
            output(str(exc))
            continue

        notices = []
        try:
            data = run_query(network, config, start_raw, end_raw, notices)
        except QueryError as exc:
            output(f"Error: {exc}")
            continue

        for note in notices:
            output(note)

        if fmt == "json":
            output(render_json_report(data))
        else:
            output(render_text_report(data))

        if output_file:
            try:
                write_report(data, fmt, output_file)
                output(f"Result appended to {output_file}")
            except OSError as exc:
                output(f"Could not write output file '{output_file}': {exc}")


def main(argv=None):
    """CLI entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        network = SubwayNetwork()
    except DataLoadError as exc:
        print(f"Error: {exc}")
        return 1

    if args.check_data:
        report = network.check_integrity()
        print(report.render())
        return 0 if report.ok else 1

    config = build_config(args)

    if config.preferred_lines:
        known = {line_key(name) for name in network.all_lines()}
        for line in config.preferred_lines:
            if line_key(line) not in known:
                print(f"Warning: preferred line '{line}' is not found in the network data.")

    print("Beijing Subway Fare Calculator")
    print(f"Mode: {config.mode}  Format: {args.fmt}"
          + (f"  Max transfers: {config.max_transfers}" if config.max_transfers is not None else ""))

    interactive_loop(network, config, args.fmt, args.output_file)
    print("Goodbye.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
