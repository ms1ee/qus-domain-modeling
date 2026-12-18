"""Command-line interface for the Beijing Subway Fare Calculation System."""

import argparse
import json
import os
import re
import sys

from data_manager import DataError, StationNotFoundError, SubwayNetwork
from path_report import format_report, format_text
from pathfinding import (DEFAULT_MAX_TRANSFERS, MAX_ALLOWED_TRANSFERS,
                         VALID_MODES, PathfindingConfig)
from route_service import RouteError, RouteService

# Accepted separators between starting and ending station (ASCII and full-width).
QUERY_SEPARATORS = (";", "；", ",", "，")
# Separators accepted in the --line_preference argument.
PREFERENCE_SEPARATOR_PATTERN = r"[,，;；、]"
EXIT_COMMANDS = {"q", "quit", "exit"}
PROMPT = "Enter 'Starting Station; Ending Station' (or 'quit' to exit): "
FORMAT_ERROR_MESSAGE = ("Input format incorrect, please use "
                        "'Starting Station; Ending Station' format")


class InputFormatError(Exception):
    """Raised when a query line does not follow the expected format."""


class QueryInputError(Exception):
    """Raised when a query refers to invalid station names."""


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        prog="beijing-subway-fare",
        description="Beijing Subway fare calculator with shortest-path routing.")
    parser.add_argument("--output_file", default=None,
                        help="export query results to this file (text is appended, "
                             "json holds all results of this session)")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=DEFAULT_MAX_TRANSFERS,
                        help=f"maximum number of transfers, 0-{MAX_ALLOWED_TRANSFERS} "
                             f"(default: {DEFAULT_MAX_TRANSFERS})")
    parser.add_argument("--line_preference", default=None,
                        help='preferred line(s), e.g. "Line 1" or "Line 1,Line 2"')
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser.parse_args(argv)


def parse_query(text):
    """Split a query line into (starting station, ending station).

    Raises:
        InputFormatError: If no separator or not exactly two non-empty parts.
    """
    for sep in QUERY_SEPARATORS:
        if sep in text:
            parts = text.split(sep)
            if len(parts) != 2:
                raise InputFormatError(text)
            start, end = parts[0].strip(), parts[1].strip()
            if not start or not end:
                raise InputFormatError(text)
            return start, end
    raise InputFormatError(text)


def parse_line_preference(text, known_lines):
    """Parse and canonicalise the --line_preference argument.

    Accepts names like "Line 1", "line 1", "1", or "1号线".

    Raises:
        ValueError: If a line name is not recognised.
    """
    if not text:
        return []
    result = []
    for part in re.split(PREFERENCE_SEPARATOR_PATTERN, text):
        part = part.strip()
        if not part:
            continue
        canonical = next((l for l in known_lines if l.lower() == part.lower()), None)
        if canonical is None:
            digits = None
            if part.isdigit():
                digits = part
            else:
                match = re.fullmatch(r"(\d+)\s*号线", part)
                if match:
                    digits = match.group(1)
            if digits is not None:
                canonical = next((l for l in known_lines
                                  if l.lower() == f"line {digits}"), None)
        if canonical is None:
            raise ValueError(f"Unknown line '{part}' in --line_preference")
        if canonical not in result:
            result.append(canonical)
    return result


def run_query(network, service, text, config, fmt):
    """Parse one query line, compute the route and return the rendered output.

    Returns:
        tuple: ``(report dict, rendered string)``.

    Raises:
        InputFormatError, QueryInputError, RouteError.
    """
    start_raw, end_raw = parse_query(text)
    try:
        start = network.resolve_station(start_raw)
    except StationNotFoundError as exc:
        raise QueryInputError(_not_found_message("Starting", start_raw, exc)) from exc
    try:
        end = network.resolve_station(end_raw)
    except StationNotFoundError as exc:
        raise QueryInputError(_not_found_message("Ending", end_raw, exc)) from exc
    report = service.query(start, end, config)
    return report, format_report(report, fmt)


def _not_found_message(role, raw, exc):
    """Build the 'station does not exist' message with optional suggestions."""
    message = (f"{role} station '{raw}' does not exist, "
               f"please check the station name")
    if exc.suggestions:
        message += f". Did you mean: {', '.join(exc.suggestions)}?"
    return message


def write_output(path, fmt, report, records):
    """Export results to ``path``.

    Text results are appended; JSON output is rewritten as an array of all
    results collected in this session.
    """
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    if fmt == "json":
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(records, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
    else:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(format_text(report) + "\n\n")


def format_integrity(result):
    """Render an IntegrityResult as text."""
    lines = ["Data integrity check: " + ("PASSED" if result.passed else "FAILED")]
    lines.append(f"Errors: {len(result.errors)}, warnings: {len(result.warnings)}")
    for msg in result.errors:
        lines.append(f"  [ERROR] {msg}")
    for msg in result.warnings:
        lines.append(f"  [WARNING] {msg}")
    return "\n".join(lines)


def main(argv=None):
    """Run the CLI. Returns the process exit code."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    args = parse_args(argv)

    try:
        network = SubwayNetwork()
    except (OSError, ValueError, KeyError, DataError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        result = network.check_integrity()
        print(format_integrity(result))
        return 0 if result.passed else 1

    try:
        preferred = parse_line_preference(args.line_preference, network.all_lines())
        config = PathfindingConfig(mode=args.mode,
                                   max_transfers=args.max_transfers,
                                   preferred_lines=preferred)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    service = RouteService(network)
    print("=" * 56)
    print("Beijing Subway Fare Calculation System")
    print("=" * 56)
    print("Enter a query such as '西直门; 国贸'. Type 'quit' to exit.")

    records = []
    while True:
        try:
            raw = input(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break
        try:
            report, rendered = run_query(network, service, text, config, args.format)
        except InputFormatError:
            print(FORMAT_ERROR_MESSAGE)
            continue
        except QueryInputError as exc:
            print(f"Error: {exc}")
            continue
        except RouteError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # keep the session alive on unexpected failures
            print(f"Error: unexpected failure while answering query: {exc}")
            continue

        print(rendered)
        print()
        records.append(report)
        if args.output_file:
            try:
                write_output(args.output_file, args.format, report, records)
                print(f"Result exported to {args.output_file}")
            except OSError as exc:
                print(f"Error: failed to write output file: {exc}")
    return 0
