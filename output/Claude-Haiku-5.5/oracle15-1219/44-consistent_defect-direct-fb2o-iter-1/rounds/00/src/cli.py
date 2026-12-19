"""Command-line interface: argument parsing, interactive query loop and export."""

import argparse
import json
import re

from data_checker import check_data
from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from network import SubwayNetwork
from pathfinding import PathfindingConfig
from query_service import PathQueryService, QueryError
from visualizer import render_json, render_text

# Accept ';' as the documented separator, and ',' (and full-width variants) too.
SEPARATOR_PATTERN = re.compile(r"[;,\uff0c\uff1b]")
QUIT_COMMANDS = {"q", "quit", "exit"}
INPUT_FORMAT_MESSAGE = (
    "Input format incorrect, please use 'Starting Station; Ending Station' format"
)


class InputFormatError(ValueError):
    """Raised when the query text does not follow the 'Start; End' format."""


def parse_query_input(text):
    """Split ``'Starting Station; Ending Station'`` into two station names."""
    parts = SEPARATOR_PATTERN.split(text)
    if len(parts) != 2:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    return start, end


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (command line)."
    )
    parser.add_argument("--output_file", default=None,
                        help="Export query results to this file.")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="Output format: text or json (default: text).")
    parser.add_argument("--mode", choices=PathfindingConfig.VALID_MODES,
                        default=PathfindingConfig.MODE_SHORTEST_DISTANCE,
                        help="Path query mode (default: shortest_distance).")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of allowed transfers.")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line name, e.g. 'Line 1'.")
    parser.add_argument("--check_data", action="store_true",
                        help="Run the data integrity check and exit.")
    return parser


class ResultExporter:
    """Keeps every rendered result of the session and writes them to a file."""

    def __init__(self, path, fmt):
        self._path = path
        self._fmt = fmt
        self._entries = []

    def add(self, rendered):
        """Record one rendered result and rewrite the output file if configured."""
        self._entries.append(rendered)

    def write(self):
        """Write all recorded results to the output file (no-op without a path)."""
        if not self._path:
            return
        with open(self._path, "w", encoding="utf-8") as handle:
            if self._fmt == "json":
                handle.write("[\n" + ",\n".join(self._entries) + "\n]\n")
            else:
                handle.write("\n\n".join(self._entries) + "\n")


def run_session(service, args, input_func=input, output=print):
    """Run the continuous query loop until the user quits.

    Returns:
        int: Process exit code (0 on normal termination).
    """
    exporter = ResultExporter(args.output_file, args.format)
    output("Beijing Subway fare calculator. Enter 'Starting Station; Ending Station'"
           " (or 'q' to quit).")
    while True:
        try:
            raw = input_func("Query> ")
        except (EOFError, KeyboardInterrupt):
            output("")
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in QUIT_COMMANDS:
            break
        try:
            start, end = parse_query_input(text)
            result = service.query(
                start,
                end,
                mode=args.mode,
                max_transfers=args.max_transfers,
                line_preference=args.line_preference,
            )
            rendered = render_json(result) if args.format == "json" else render_text(result)
        except InputFormatError as exc:
            output(str(exc))
            continue
        except QueryError as exc:
            output(f"Error: {exc}")
            continue
        except Exception as exc:  # keep the session alive on unexpected failures
            output(f"Unexpected error while processing query: {exc}")
            continue

        output(rendered)
        exporter.add(rendered)
        if args.output_file:
            try:
                exporter.write()
            except OSError as exc:
                output(f"Error: cannot write output file: {exc}")
    return 0


def main(argv=None, input_func=input, output=print):
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        output("Error: --max_transfers must be a non-negative integer")
        return 2

    try:
        raw = load_subway_data(DATA_FILE_PATH)
    except DataLoadError as exc:
        output(f"Error: {exc}")
        return 1

    if args.check_data:
        report = check_data(raw)
        output(report.render())
        return 0 if report.ok else 1

    try:
        network = SubwayNetwork(raw)
    except ValueError as exc:
        output(f"Error: invalid subway data: {exc}")
        return 1

    service = PathQueryService(network)
    return run_session(service, args, input_func, output)
