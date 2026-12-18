"""Command-line entry point for the Beijing Subway fare calculation system.

Usage examples:
    python src/main.py
    python src/main.py --mode least_transfer --format json
    python src/main.py --max_transfers 2 --line_preference "Line 1" --output_file out.txt
    python src/main.py --check_data
"""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import argparse
from typing import Callable, Optional, Sequence

from data_loader import DataLoadError
from network import SubwayNetwork
from pathfinding import MODE_COMPREHENSIVE, VALID_MODES, PathfindingConfig
from query_service import FareQueryService, QueryError
from report import render_report

EXIT_COMMANDS = ("quit", "exit", "q")


def _non_negative_int(value: str) -> int:
    """argparse type: a non-negative integer."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer: {value!r}") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("must be a non-negative integer")
    return number


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(description="Beijing Subway fare calculation system")
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_COMPREHENSIVE,
                        help="path query mode (default: comprehensive)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def run_integrity_check(network: SubwayNetwork, out: Callable[[str], None] = print) -> int:
    """Print the data integrity report. Returns 0 if passed, 1 otherwise."""
    passed, messages = network.check_integrity()
    out("Data integrity check report:")
    for message in messages:
        out("  " + message)
    out("Result: PASSED" if passed else "Result: FAILED")
    return 0 if passed else 1


def _append_to_file(path: str, text: str, err: Callable[[str], None]) -> None:
    """Append a rendered result to the output file, reporting any I/O problem."""
    try:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(text + "\n")
    except OSError as exc:
        err(f"Error: cannot write output file '{path}': {exc}")


def run_interactive(
    service: FareQueryService,
    config: PathfindingConfig,
    fmt: str,
    output_file: Optional[str],
    input_func: Callable[[str], str] = input,
    out: Callable[[str], None] = print,
    err: Callable[[str], None] = None,
) -> int:
    """Run the continuous query loop until the user quits or input ends."""
    err = err or (lambda msg: print(msg, file=sys.stderr))
    out("Beijing Subway Fare Calculator")
    out("Enter 'Starting Station; Ending Station' to query, or 'quit' to exit.")
    while True:
        try:
            text = input_func("Route> ")
        except (EOFError, KeyboardInterrupt):
            out("")
            return 0
        text = text.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            return 0
        try:
            result = service.query_text(text, config)
        except QueryError as exc:
            out(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: never crash the interactive loop
            out(f"Error: unexpected failure during query: {exc}")
            continue

        for note in result.notes:
            out(f"Note: {note}")
        out(render_report(result, fmt, indent=True))
        if output_file:
            _append_to_file(output_file, render_report(result, fmt, indent=False)
                            if fmt == "json" else render_report(result, "text"), err)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        network = SubwayNetwork()
    except (DataLoadError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_integrity_check(network)

    config = PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=[args.line_preference] if args.line_preference else [],
    )
    service = FareQueryService(network)
    return run_interactive(service, config, args.format, args.output_file)


if __name__ == "__main__":
    sys.exit(main())
