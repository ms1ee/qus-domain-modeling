"""Command-line interface: argument parsing, input validation and continuous query loop."""

from __future__ import annotations

import argparse
import difflib
import re
import sys
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from src.data_loader import DataLoadError
from src.data_manager import DataManager
from src.fare_calculator import FareCalculationError
from src.models import Query
from src.pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathNotFoundError
from src.report import render_report, write_report
from src.route_planner import plan_route

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_WORDS = ("quit", "exit", "q")


class InputFormatError(ValueError):
    """The query text does not follow the 'Start; End' format."""


class StationNotFoundError(ValueError):
    """A station name does not match any official station."""


class LogicValidationError(ValueError):
    """The query is logically invalid (e.g. identical endpoints)."""


def _canonical_key(text: str) -> str:
    """Normalize a station name for lenient matching (case, spaces, trailing 站/station)."""
    key = re.sub(r"\s+", "", text).lower()
    for suffix in ("station", "站"):
        if key.endswith(suffix) and len(key) > len(suffix):
            key = key[: -len(suffix)]
    return key


class StationResolver:
    """Maps user-entered station names onto official station names."""

    def __init__(self, names: Iterable[str]) -> None:
        self._names: List[str] = sorted(set(names))
        self._exact = set(self._names)
        self._index: Dict[str, str] = {}
        for name in self._names:
            self._index.setdefault(_canonical_key(name), name)

    def resolve(self, raw: str, role: str) -> str:
        """Return the official station name for ``raw``.

        ``role`` is 'Starting' or 'Ending' and is used in error messages.
        """
        text = raw.strip()
        if text in self._exact:
            return text
        key = _canonical_key(text)
        if key and key in self._index:
            return self._index[key]
        message = f"{role} station '{text}' does not exist, please check the station name"
        suggestions = difflib.get_close_matches(text, self._names, n=3, cutoff=0.6)
        if suggestions:
            message += f" (did you mean: {', '.join(suggestions)}?)"
        raise StationNotFoundError(message)


def parse_query_text(text: str) -> Tuple[str, str]:
    """Split 'Starting Station; Ending Station' into its two parts."""
    parts = text.split(";")
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    return parts[0].strip(), parts[1].strip()


def canonicalize_line_preference(value: str, known_lines: Iterable[str]) -> str:
    """Map user-entered line names (e.g. 'line 1') onto official line names."""
    index = {re.sub(r"\s+", "", line).lower(): line for line in known_lines}
    result: List[str] = []
    for part in value.split(","):
        part = part.strip()
        if not part:
            continue
        key = re.sub(r"\s+", "", part).lower()
        if key not in index:
            raise ValueError(f"unknown line '{part}' in --line_preference")
        if index[key] not in result:
            result.append(index[key])
    return ",".join(result)


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (interactive CLI)."
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="export the most recent query result to this file",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="output format: text or json (default: text)",
    )
    parser.add_argument(
        "--mode",
        choices=VALID_MODES,
        default=MODE_SHORTEST_DISTANCE,
        help="path query mode (default: shortest_distance)",
    )
    parser.add_argument(
        "--max_transfers",
        type=int,
        default=None,
        help="maximum number of transfers allowed",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help="preferred line(s), e.g. 'Line 1' or 'Line 1,Line 2'",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="run the data integrity check and exit",
    )
    return parser


class SubwayCLI:
    """Interactive query loop supporting continuous queries."""

    def __init__(
        self,
        manager: DataManager,
        args: argparse.Namespace,
        input_func: Callable[[str], str] = input,
        output=None,
    ) -> None:
        self.manager = manager
        self.args = args
        self._input = input_func
        self._out = output if output is not None else sys.stdout
        self.resolver = StationResolver(manager.network.name_to_number.keys())

    def _print(self, text: str) -> None:
        print(text, file=self._out)

    def run(self) -> int:
        """Run the query loop until the user quits or input ends."""
        self._print("Beijing Subway fare calculator.")
        self._print("Enter 'Starting Station; Ending Station' (type 'quit' to exit).")
        while True:
            try:
                line = self._input("> ")
            except (EOFError, KeyboardInterrupt):
                self._print("")
                break
            text = line.strip()
            if not text:
                continue
            if text.lower() in EXIT_WORDS:
                break
            self.process_once(text)
        return 0

    def process_once(self, text: str) -> bool:
        """Process a single query line. Returns True on success."""
        try:
            start_raw, end_raw = parse_query_text(text)
            start = self.resolver.resolve(start_raw, "Starting")
            end = self.resolver.resolve(end_raw, "Ending")
            if start == end:
                raise LogicValidationError("Starting station cannot be the same as the ending station")
            query = Query(
                start_station=start,
                end_station=end,
                mode=self.args.mode,
                max_transfers=self.args.max_transfers,
                line_preference=self.args.line_preference,
            )
            route = plan_route(self.manager.network, query)
            content = render_report(query, route, self.args.format)
            self._print(content)
            if self.args.output_file:
                write_report(content, self.args.output_file)
                self._print(f"Result written to {self.args.output_file}")
            return True
        except (InputFormatError, StationNotFoundError, LogicValidationError) as exc:
            self._print(f"Error: {exc}")
        except PathNotFoundError as exc:
            self._print(f"Error: no route found for this query ({exc})")
        except FareCalculationError as exc:
            self._print(f"Fare calculation error: {exc}")
        except OSError as exc:
            self._print(f"Error: cannot write output file: {exc}")
        except (ValueError, KeyError) as exc:
            self._print(f"Path calculation error: {exc}")
        return False


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    manager = DataManager()
    try:
        manager.load()
    except DataLoadError as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = manager.check_integrity()
        print(report.to_text())
        return 0 if report.passed else 1

    if args.line_preference:
        try:
            args.line_preference = canonicalize_line_preference(args.line_preference, manager.line_names())
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2

    cli = SubwayCLI(manager, args)
    return cli.run()
