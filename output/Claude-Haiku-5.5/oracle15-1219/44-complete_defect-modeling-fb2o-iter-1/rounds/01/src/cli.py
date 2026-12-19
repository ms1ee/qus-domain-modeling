"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import sys
from typing import Any, Dict, List, Optional, Tuple

from data_manager import DataManager
from network import SubwayNetwork
from pathfinding import VALID_MODES, PathfindingConfig, ShortestPath
from report import ReportFormatter, build_route, summarize

QUIT_WORDS = ("quit", "exit", "q")
INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class QueryInputError(ValueError):
    """Raised for invalid user query input."""


class PathCalculationError(RuntimeError):
    """Raised when a path cannot be computed."""


class FareCalculationError(RuntimeError):
    """Raised when the fare cannot be computed."""


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (shortest path and fare query)."
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), e.g. 'Line 1' (comma separated for several)")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser


def parse_line_preference(value: Optional[str]) -> List[str]:
    """Split a comma separated line preference string into a list of line names."""
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


class SubwayCLI:
    """Interactive query loop supporting continuous queries."""

    def __init__(self, args: argparse.Namespace, config: PathfindingConfig,
                 data_manager: DataManager, input_func=input) -> None:
        self.args = args
        self.config = config
        self.data_manager = data_manager
        self.input_func = input_func
        self.formatter = ReportFormatter(args.format)
        self.network: Optional[SubwayNetwork] = None

    # ----- data integrity ------------------------------------------------
    def check_data(self) -> int:
        """Run the data integrity check and print the result. Returns an exit code."""
        problems = self.data_manager.check_integrity()
        if not problems:
            print("Data integrity check passed.")
            return 0
        print(f"Data integrity check found {len(problems)} problem(s):")
        for problem in problems:
            print(f"  - {problem}")
        return 1

    # ----- input handling ------------------------------------------------
    def parse_query(self, text: str) -> Tuple[str, str]:
        """Validate a 'Starting Station; Ending Station' input and return official names.

        Raises:
            QueryInputError: with a user-facing message if the input is invalid.
        """
        parts = text.split(";")
        if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
            raise QueryInputError(INPUT_FORMAT_MESSAGE)
        start_raw, end_raw = parts[0].strip(), parts[1].strip()

        start = self.network.official_name(start_raw)
        if start is None:
            raise QueryInputError(
                f"Starting station '{start_raw}' does not exist, please check the station name")
        end = self.network.official_name(end_raw)
        if end is None:
            raise QueryInputError(
                f"Ending station '{end_raw}' does not exist, please check the station name")
        if start == end:
            raise QueryInputError("Starting station cannot be the same as the ending station")
        return start, end

    # ----- query processing ----------------------------------------------
    def answer_query(self, start: str, end: str) -> Tuple[Dict[str, Any], Any, Any]:
        """Compute route and summary for a validated query.

        Raises:
            PathCalculationError: if no route exists or the search fails.
            FareCalculationError: if the fare cannot be computed.
        """
        source = self.network.number_of(start)
        target = self.network.number_of(end)
        try:
            sp = ShortestPath(self.network.graph, source, self.config)
            if not sp.has_path(target):
                raise PathCalculationError(
                    f"No route found between '{start}' and '{end}' with the given constraints")
            nodes, edges = sp.path_with_edges(target)
            route = build_route(self.network, nodes, edges)
            route.transfer_count = sp.get_transfer_count(target)
        except PathCalculationError:
            raise
        except Exception as exc:
            raise PathCalculationError(f"path calculation failed: {exc}") from exc

        try:
            summary = summarize(route)
        except Exception as exc:
            raise FareCalculationError(f"fare calculation failed: {exc}") from exc

        query = {
            "start": start,
            "end": end,
            "mode": self.config.mode,
            "max_transfers": self.config.max_transfers,
            "line_preference": list(self.config.preferred_lines),
        }
        return query, route, summary

    def _write_output(self, text: str) -> None:
        """Append query output to the output file if one was specified."""
        if not self.args.output_file:
            return
        try:
            with open(self.args.output_file, "a", encoding="utf-8") as fh:
                fh.write(text + "\n\n")
        except OSError as exc:
            print(f"Error: cannot write output file: {exc}")

    # ----- main loop -----------------------------------------------------
    def run(self) -> int:
        """Run the CLI. Returns a process exit code."""
        if self.args.check_data:
            return self.check_data()

        try:
            self.network = self.data_manager.load_network()
        except (ValueError, KeyError, TypeError) as exc:
            print(f"Error: subway data is invalid: {exc}")
            return 1

        print("Beijing Subway Fare Calculator")
        print("Enter a query as 'Starting Station; Ending Station' (type 'quit' to exit).")
        while True:
            try:
                raw = self.input_func("Query> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            text = raw.strip()
            if not text:
                continue
            if text.lower() in QUIT_WORDS:
                break

            try:
                start, end = self.parse_query(text)
            except QueryInputError as exc:
                print(f"Error: {exc}")
                continue

            try:
                query, route, summary = self.answer_query(start, end)
            except PathCalculationError as exc:
                print(f"Error: {exc}")
                continue
            except FareCalculationError as exc:
                print(f"Error: {exc}")
                continue
            except Exception as exc:
                print(f"Error: unexpected failure: {exc}")
                continue

            try:
                output = self.formatter.render(query, route, summary)
            except Exception as exc:
                print(f"Error: cannot render report: {exc}")
                continue

            print(output)
            self._write_output(output)
        return 0


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point. Parses arguments and runs the interactive CLI."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=parse_line_preference(args.line_preference),
        )
    except ValueError as exc:
        parser.error(str(exc))
        return 2

    try:
        data_manager = DataManager()
    except (OSError, ValueError) as exc:
        print(f"Error: cannot load subway data: {exc}", file=sys.stderr)
        return 1

    cli = SubwayCLI(args, config, data_manager)
    return cli.run()
