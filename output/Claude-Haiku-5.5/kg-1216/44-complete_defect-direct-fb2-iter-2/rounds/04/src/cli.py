"""Command-line interface for the Beijing Subway fare calculation system."""
from __future__ import annotations

import argparse
import os
import sys
from typing import Optional, Sequence, TextIO

from data_manager import SubwayNetwork
from errors import SubwayError
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig
from query_service import SubwayFareService
from visualization import render_json, render_text

FORMAT_CHOICES = ("text", "json")
EXIT_WORDS = {"quit", "exit", "q"}
PROMPT = "Enter query ('Starting Station; Ending Station', or 'quit' to exit): "


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the argument parser for the command-line interface."""
    parser = argparse.ArgumentParser(
        prog="beijing_subway_fare",
        description="Beijing Subway shortest-route and fare calculator.",
    )
    parser.add_argument("--output_file", default=None,
                        help="Append query results to this file in addition to the console.")
    parser.add_argument("--format", dest="format", choices=FORMAT_CHOICES, default="text",
                        help="Output format: text or json (default: text).")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="Path query mode (default: shortest_distance).")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of allowed transfers.")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line(s), e.g. 'Line 1' or 'Line 1,Line 2'.")
    parser.add_argument("--check_data", action="store_true",
                        help="Run the data integrity check and exit.")
    return parser


def parse_line_preference(value: Optional[str]) -> list[str]:
    """Split a comma-separated line preference string into a list of line names."""
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def render_result(result, output_format: str) -> str:
    """Render a route result in the requested output format."""
    return render_json(result) if output_format == "json" else render_text(result)


def append_to_file(path: str, content: str) -> None:
    """Append a rendered result to the output file, creating it if necessary."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(content + "\n\n")


def run_integrity_check(network: SubwayNetwork, out: TextIO) -> int:
    """Print the data integrity report.

    Returns:
        0 if the data passed (no errors), 1 otherwise.
    """
    report = network.check_integrity()
    out.write("Subway data integrity check\n")
    out.write(f"Stations: {network.num_stations}, connections: {network.num_connections}, "
              f"lines: {len(network.lines())}\n")
    if report.errors:
        out.write(f"Errors ({len(report.errors)}):\n")
        for message in report.errors:
            out.write(f"  - {message}\n")
    if report.warnings:
        out.write(f"Warnings ({len(report.warnings)}):\n")
        for message in report.warnings:
            out.write(f"  - {message}\n")
    if report.ok and not report.warnings:
        out.write("All checks passed.\n")
    elif report.ok:
        out.write("Checks passed with warnings.\n")
    else:
        out.write("Checks FAILED.\n")
    return 0 if report.ok else 1


def run_query_loop(
    service: SubwayFareService,
    config: PathfindingConfig,
    output_format: str,
    output_file: Optional[str],
    inp: TextIO,
    out: TextIO,
) -> None:
    """Process queries continuously until the user quits or input ends."""
    out.write("Beijing Subway fare calculator. Type 'quit' to exit.\n")
    while True:
        out.write(PROMPT)
        out.flush()
        line = inp.readline()
        if line == "":
            out.write("\n")
            break
        query = line.strip()
        if not query:
            continue
        if query.lower() in EXIT_WORDS:
            break

        try:
            result = service.query(query, config)
            content = render_result(result, output_format)
            out.write(content + "\n")
            if output_file:
                append_to_file(output_file, content)
        except SubwayError as exc:
            out.write(f"Error: {exc}\n")
        except OSError as exc:
            out.write(f"Error writing output file '{output_file}': {exc}\n")
        except Exception as exc:  # Safety net so one bad query never stops the session.
            out.write(f"Unexpected error while processing query: {exc}\n")


def main(argv: Optional[Sequence[str]] = None,
         stdin: Optional[TextIO] = None,
         stdout: Optional[TextIO] = None) -> int:
    """Program entry point.

    Returns:
        Process exit code.
    """
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    out = stdout if stdout is not None else sys.stdout
    inp = stdin if stdin is not None else sys.stdin

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        network = SubwayNetwork()
    except (OSError, ValueError, SubwayError) as exc:
        out.write(f"Failed to load subway data: {exc}\n")
        return 1

    if args.check_data:
        return run_integrity_check(network, out)

    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=parse_line_preference(args.line_preference),
        )
    except ValueError as exc:
        parser.error(str(exc))
        return 2

    service = SubwayFareService(network)
    run_query_loop(service, config, args.format, args.output_file, inp, out)
    return 0
