"""Command-line interface for the Beijing Subway fare calculation system.

Usage examples::

    python src/main.py
    python src/main.py --mode least_transfer --format json --output_file out/result.json
    python src/main.py --line_preference "Line 1" --max_transfers 3
    python src/main.py --check_data
"""

import argparse
import re
import sys
from typing import Callable, List, Optional, Sequence, Tuple

import report
from integrity import DataIntegrityChecker
from pathfinding import DEFAULT_MAX_TRANSFERS, DEFAULT_MODE, SUPPORTED_MODES
from repository import DataRepository
from route_service import QueryError, RouteService

EXIT_COMMANDS = ("q", "quit", "exit")
SEPARATOR_PATTERN = re.compile(r"[;,\uff1b\uff0c]")
FORMAT_CHOICES = ("text", "json")


class InputFormatError(ValueError):
    """Raised when a query line does not follow the 'Start; End' format."""


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation system (CLI).",
    )
    parser.add_argument("--output_file", default=None,
                        help="Write each query result to this file (overwritten per query).")
    parser.add_argument("--format", choices=FORMAT_CHOICES, default="text",
                        help="Output format: text or json (default: text).")
    parser.add_argument("--mode", choices=SUPPORTED_MODES, default=DEFAULT_MODE,
                        help="Path query mode (default: shortest_distance).")
    parser.add_argument("--max_transfers", type=int, default=DEFAULT_MAX_TRANSFERS,
                        help="Maximum number of transfers allowed (default: 10).")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line(s), comma separated, e.g. 'Line 1'.")
    parser.add_argument("--check_data", action="store_true",
                        help="Run the data integrity check and exit.")
    return parser


def parse_query_line(text: str) -> Tuple[str, str]:
    """Split a 'Starting Station; Ending Station' line into its two parts.

    Raises:
        InputFormatError: If the line does not contain exactly two non-empty parts.
    """
    parts = [part.strip() for part in SEPARATOR_PATTERN.split(text)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise InputFormatError(
            "Input format incorrect, please use 'Starting Station; Ending Station' format"
        )
    return parts[0], parts[1]


def parse_line_preference(text: Optional[str], known_lines: Sequence[str]) -> Tuple[List[str], List[str]]:
    """Parse the --line_preference value into canonical line names.

    Bare numbers such as '1' are treated as 'Line 1'. Matching is case-insensitive.

    Returns:
        ``(preferred_lines, warnings)``.
    """
    if not text:
        return [], []
    lookup = {line.lower(): line for line in known_lines}
    preferred: List[str] = []
    warnings: List[str] = []
    for raw in text.split(","):
        item = raw.strip()
        if not item:
            continue
        candidate = f"Line {item}" if item.isdigit() else item
        resolved = lookup.get(candidate.lower())
        if resolved is None:
            warnings.append(f"'{item}' is not a known line name; the preference has no effect unless it matches")
            resolved = candidate
        if resolved not in preferred:
            preferred.append(resolved)
    return preferred, warnings


def process_query(service: RouteService, text: str, options: argparse.Namespace, preferred: List[str]) -> str:
    """Run one query from a raw input line and return the rendered report.

    Raises:
        InputFormatError, QueryError, or any unexpected calculation exception.
    """
    start, end = parse_query_line(text)
    result = service.query(
        start,
        end,
        mode=options.mode,
        max_transfers=options.max_transfers,
        preferred_lines=preferred,
    )
    return report.render(result, options.format)


def run_interactive(
    service: RouteService,
    options: argparse.Namespace,
    preferred: List[str],
    input_func: Callable[[str], str] = input,
    output_func: Callable[[str], None] = print,
) -> int:
    """Run the continuous query loop until the user quits or input ends.

    Returns:
        Process exit code (0 on normal exit).
    """
    output_func("Beijing Subway Fare Calculation System")
    output_func("Enter 'Starting Station; Ending Station' to query, or 'q' to quit.")
    while True:
        try:
            line = input_func("> ")
        except (EOFError, KeyboardInterrupt):
            output_func("")
            break
        text = line.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break

        try:
            content = process_query(service, text, options, preferred)
        except InputFormatError as exc:
            output_func(f"Error: {exc}")
            continue
        except QueryError as exc:
            output_func(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: keep the loop alive on unexpected failures
            output_func(f"Error: unexpected failure while processing query: {exc}")
            continue

        output_func(content)
        if options.output_file:
            try:
                written = report.write_report(content, options.output_file)
                output_func(f"Result written to {written}")
            except OSError as exc:
                output_func(f"Error: cannot write output file: {exc}")
        output_func("")

    output_func("Goodbye.")
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    if args.max_transfers < 0:
        parser.error("--max_transfers must not be negative")

    try:
        repository = DataRepository()
    except Exception as exc:
        print(f"Error: failed to load subway data: {exc}")
        return 1

    if args.check_data:
        checker = DataIntegrityChecker(repository)
        passed = checker.run_checks()
        print(checker.report())
        return 0 if passed else 1

    preferred, warnings = parse_line_preference(args.line_preference, repository.line_names())
    for warning in warnings:
        print(f"Warning: {warning}")

    service = RouteService(repository)
    return run_interactive(service, args, preferred)


if __name__ == "__main__":
    sys.exit(main())
