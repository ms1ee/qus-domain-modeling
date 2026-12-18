"""Command-line interface for the Beijing Subway fare calculation system."""

from __future__ import annotations

import argparse
from typing import Callable, Sequence

from data_manager import DataManager, IntegrityReport
from errors import InputFormatError, SubwayError
from path_service import SubwayQueryService
from pathfinding import (
    MODE_SHORTEST_DISTANCE,
    VALID_MODES,
    PathfindingConfig,
)
from report import export_to_file, format_result

EXIT_WORDS = {"quit", "exit", "q"}


def _non_negative_int(value: str) -> int:
    """argparse type: parse a non-negative integer."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer: {value!r}") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value must be non-negative")
    return number


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway route and fare calculator.",
    )
    parser.add_argument("--output_file", default=None,
                        help="export the latest query result to this file")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. 'Line 1' (comma-separated for several)")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def parse_query_input(text: str) -> tuple[str, str]:
    """Split a 'Starting Station; Ending Station' query into its two parts.

    Both ';' and the full-width '；' are accepted as separators.

    Raises:
        InputFormatError: if the input does not contain exactly two non-empty parts.
    """
    parts = text.replace("；", ";").split(";")
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise InputFormatError()
    return parts[0].strip(), parts[1].strip()


def parse_line_preference(value: str | None) -> list[str]:
    """Parse the --line_preference value into a list of line names."""
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def build_config(args: argparse.Namespace) -> PathfindingConfig:
    """Build a PathfindingConfig from parsed command-line arguments."""
    return PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=parse_line_preference(args.line_preference),
    )


def run_check_data(manager: DataManager, out: Callable[[str], None] = print) -> int:
    """Run the data integrity check, print the report and return an exit code."""
    report: IntegrityReport = manager.check_integrity()
    for line in report.as_lines():
        out(line)
    return 0 if report.is_ok else 1


def run_interactive(
    service: SubwayQueryService,
    config: PathfindingConfig,
    fmt: str,
    output_file: str | None,
    input_func: Callable[[str], str] = input,
    out: Callable[[str], None] = print,
) -> int:
    """Run the continuous query loop until the user quits or input ends."""
    out("Beijing Subway fare calculator.")
    out("Enter 'Starting Station; Ending Station' to query (type 'quit' to exit).")

    while True:
        try:
            raw = input_func("> ")
        except (EOFError, KeyboardInterrupt):
            out("")
            return 0

        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            return 0

        try:
            start, end = parse_query_input(text)
            result = service.query(start, end, config)
            rendered = format_result(result, fmt)
            out(rendered)
            if output_file:
                export_to_file(rendered, output_file)
                out(f"Result exported to {output_file}")
        except SubwayError as exc:
            out(f"Error: {exc}")
        except OSError as exc:
            out(f"Error: could not write output file: {exc}")
        except Exception as exc:  # keep the session alive on unexpected failures
            out(f"Unexpected error: {exc}")


def main(argv: Sequence[str] | None = None) -> int:
    """Program entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        manager = DataManager.from_file()
    except (OSError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}")
        return 1

    if args.check_data:
        return run_check_data(manager)

    try:
        config = build_config(args)
    except ValueError as exc:
        print(f"Error: {exc}")
        return 2

    network = manager.build_network()
    if config.preferred_lines:
        for line in config.preferred_lines:
            if line not in network.lines:
                print(f"Warning: line '{line}' is not in the network; preference has no effect")

    service = SubwayQueryService(network)
    return run_interactive(service, config, args.format, args.output_file)
