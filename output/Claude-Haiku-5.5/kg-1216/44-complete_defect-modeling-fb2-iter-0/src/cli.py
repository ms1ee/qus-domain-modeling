"""Command-line interface for the Beijing Subway fare calculation system.

Usage examples::

    python src/main.py
    python src/main.py --mode least_transfer --format json --output_file out.jsonl
    python src/main.py --max_transfers 1 --line_preference "Line 1"
    python src/main.py --check_data
"""
import argparse
import sys
from dataclasses import dataclass, field
from typing import Callable, List, Optional

from errors import InputFormatError, SubwayError
from integrity import check_integrity
from network import SubwayNetwork
from pathfinding import (MODE_COMPREHENSIVE, MODE_LEAST_TRANSFER,
                         MODE_SHORTEST_DISTANCE, PathfindingConfig)
from query import SubwayQueryService
from reporting import FORMAT_JSON, FORMAT_TEXT, build_report

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
PROMPT = "Enter 'Starting Station; Ending Station' (or 'quit' to exit): "
QUIT_WORDS = ("quit", "exit", "q")


@dataclass
class QuerySettings:
    """Settings applied to every query of an interactive session."""

    output_file: Optional[str] = None
    fmt: str = FORMAT_TEXT
    mode: str = MODE_SHORTEST_DISTANCE
    max_transfers: Optional[int] = None
    preferred_lines: List[str] = field(default_factory=list)


def _non_negative_int(text):
    """argparse type helper accepting non-negative integers only."""
    try:
        value = int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: '{text}'") from exc
    if value < 0:
        raise argparse.ArgumentTypeError("value must be a non-negative integer")
    return value


def build_arg_parser():
    """Create the argparse parser for the program."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI).")
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", dest="fmt", choices=[FORMAT_TEXT, FORMAT_JSON],
                        default=FORMAT_TEXT, help="output format (default: text)")
    parser.add_argument("--mode", choices=[MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER,
                                           MODE_COMPREHENSIVE],
                        default=MODE_SHORTEST_DISTANCE, help="path query mode")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def parse_query_text(text):
    """Split user input 'Starting Station; Ending Station' into two names.

    Raises:
        InputFormatError: If the input does not contain exactly two non-empty parts.
    """
    if text is None:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    normalized = text.replace("\uff1b", ";")  # accept full-width semicolon too
    parts = normalized.split(";")
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    return parts[0].strip(), parts[1].strip()


def _append_to_file(path, content):
    """Append ``content`` followed by a newline to ``path``."""
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(content + "\n")


def run_interactive(network, service, settings: QuerySettings,
                    input_fn: Callable[[str], str] = input,
                    output_fn: Callable[[str], None] = print) -> int:
    """Run the continuous query loop until the user quits or input ends.

    Returns:
        Exit code (0 on normal termination).
    """
    while True:
        try:
            raw = input_fn(PROMPT)
        except (EOFError, KeyboardInterrupt):
            output_fn("")
            break
        text = (raw or "").strip()
        if not text:
            continue
        if text.lower() in QUIT_WORDS:
            break

        try:
            start_name, end_name = parse_query_text(text)
            config = PathfindingConfig(mode=settings.mode,
                                       max_transfers=settings.max_transfers,
                                       preferred_lines=settings.preferred_lines)
            result = service.run(start_name, end_name, config)
            report = build_report(result, settings.fmt,
                                  compact=bool(settings.output_file) and settings.fmt == FORMAT_JSON)
            output_fn(report.content)
            if settings.output_file:
                try:
                    _append_to_file(settings.output_file, report.content)
                    output_fn(f"Result appended to {settings.output_file}")
                except OSError as exc:
                    output_fn(f"Error: cannot write output file: {exc}")
        except SubwayError as exc:
            output_fn(f"Error: {exc}")
        except (ValueError, TypeError) as exc:
            output_fn(f"Error: invalid query: {exc}")
        except Exception as exc:  # last-resort guard keeps the session alive
            output_fn(f"Error: unexpected failure while answering query: {exc}")
    return 0


def main(argv=None, input_fn=input, output_fn=print) -> int:
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        network = SubwayNetwork()
    except SubwayError as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = check_integrity(network)
        for line in report.summary_lines():
            print(line)
        return 0 if report.passed else 1

    preferred = []
    if args.line_preference:
        official = network.find_line(args.line_preference)
        if official is None:
            parser.error(f"line preference '{args.line_preference}' does not exist")
        preferred = [official]

    settings = QuerySettings(output_file=args.output_file, fmt=args.fmt, mode=args.mode,
                             max_transfers=args.max_transfers, preferred_lines=preferred)
    service = SubwayQueryService(network)
    print("Beijing Subway fare calculator. Type 'Starting Station; Ending Station'.")
    return run_interactive(network, service, settings, input_fn, output_fn)
