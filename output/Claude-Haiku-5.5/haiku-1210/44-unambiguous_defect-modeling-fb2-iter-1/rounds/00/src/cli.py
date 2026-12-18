"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import sys
from typing import List, Optional

from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from data_manager import DataIntegrityChecker
from pathfinding import VALID_MODES, PathfindingConfig, normalize_line_name
from reporting import SUPPORTED_FORMATS, generate_report
from route_service import (
    CalculationError,
    InputFormatError,
    NoRouteError,
    SameStationError,
    StationNotFoundError,
    parse_station_pair,
    plan_route,
)
from subway_network import SubwayNetwork

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2

HELP_TEXT = (
    "Enter a query as 'Starting Station; Ending Station' (',' also accepted).\n"
    "Commands: 'help' shows this message, 'quit' / 'exit' / 'q' leaves the program."
)


def _non_negative_int(value: str) -> int:
    """argparse type helper accepting only non-negative integers."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: '{value}'") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value must be zero or positive")
    return number


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation system (Dijkstra-based route search).",
    )
    parser.add_argument("--output_file", default=None,
                        help="Write each query result to this file in addition to the console.")
    parser.add_argument("--format", choices=SUPPORTED_FORMATS, default="text",
                        help="Output format: text or json (default: text).")
    parser.add_argument("--mode", choices=VALID_MODES, default="shortest_distance",
                        help="Path query mode (default: shortest_distance).")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="Maximum number of allowed line transfers.")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line name, e.g. 'Line 1'.")
    parser.add_argument("--check_data", action="store_true",
                        help="Run the data integrity check and exit.")
    return parser


class QuerySession:
    """Interactive loop that answers queries until the user quits."""

    def __init__(
        self,
        network: SubwayNetwork,
        config: PathfindingConfig,
        output_format: str,
        output_file: Optional[str],
    ) -> None:
        self.network = network
        self.config = config
        self.output_format = output_format
        self.output_file = output_file
        self._output_started = False

    def run(self) -> int:
        """Run the read-evaluate-print loop until EOF or a quit command."""
        print("Beijing Subway Fare Calculator")
        print(HELP_TEXT)
        while True:
            try:
                raw = input("Query> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            text = raw.strip()
            if not text:
                continue
            lowered = text.lower()
            if lowered in ("q", "quit", "exit"):
                break
            if lowered in ("help", "?"):
                print(HELP_TEXT)
                continue
            self.handle_query(text)
        return EXIT_OK

    def handle_query(self, text: str) -> bool:
        """Process a single query. Returns True on success."""
        try:
            start_raw, end_raw = parse_station_pair(text)
            query, path = plan_route(self.network, start_raw, end_raw, self.config)
        except InputFormatError as exc:
            print(f"Error: {exc}")
            return False
        except StationNotFoundError as exc:
            print(f"Error: {exc}")
            return False
        except SameStationError as exc:
            print(f"Error: {exc}")
            return False
        except NoRouteError as exc:
            print(f"Error: {exc}")
            return False
        except CalculationError as exc:
            print(f"Calculation error: {exc}")
            return False
        except Exception as exc:  # noqa: BLE001 - keep the interactive loop alive
            print(f"Unexpected error: {exc}")
            return False

        try:
            report = generate_report(query, path, self.output_format)
        except Exception as exc:  # noqa: BLE001
            print(f"Report generation error: {exc}")
            return False

        print(report.content)
        if self.output_file:
            self._write_output(report.content)
        return True

    def _write_output(self, content: str) -> None:
        """Append a rendered report to the output file (first write truncates it)."""
        mode = "a" if self._output_started else "w"
        try:
            with open(self.output_file, mode, encoding="utf-8") as handle:
                handle.write(content)
                handle.write("\n")
            self._output_started = True
        except OSError as exc:
            print(f"Error: cannot write output file '{self.output_file}': {exc}")


def main(argv: Optional[List[str]] = None) -> int:
    """Entry point for the command-line application.

    Returns:
        Process exit code.
    """
    parser = build_arg_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else EXIT_USAGE

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return EXIT_ERROR

    network = SubwayNetwork(data)

    if args.check_data:
        report = DataIntegrityChecker().check(network)
        print(report.to_text())
        return EXIT_OK if report.passed else EXIT_ERROR

    preferred: List[str] = []
    if args.line_preference is not None and args.line_preference.strip():
        preferred = [args.line_preference.strip()]
        if network.find_line(preferred[0]) is None:
            print(f"Warning: line '{preferred[0]}' is not a known line in the network")

    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return EXIT_USAGE

    session = QuerySession(network, config, args.format, args.output_file)
    return session.run()


__all__ = ["main", "build_arg_parser", "QuerySession", "normalize_line_name"]
