"""Command-line interface: argument parsing, interactive session and data check."""

import argparse
import sys
from dataclasses import dataclass
from typing import List, Optional

from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from data_manager import DataIntegrityChecker
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES
from query_service import QueryError, QueryResult, SubwayService
from route_report import render_json, render_text, write_report

EXIT_WORDS = ("quit", "exit", "q")


@dataclass
class CommandLineOptions:
    """Options parsed from the command line."""

    output_file: Optional[str] = None
    format: str = "text"
    mode: str = MODE_SHORTEST_DISTANCE
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None
    check_data: bool = False


def _non_negative_int(value: str) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: '{value}'") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value must be non-negative")
    return number


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the argument parser for the CLI."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI)."
    )
    parser.add_argument("--output_file", default=None,
                        help="write query results to this file")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def parse_args(argv: Optional[List[str]] = None) -> CommandLineOptions:
    """Parse command-line arguments into CommandLineOptions."""
    args = build_arg_parser().parse_args(argv)
    return CommandLineOptions(
        output_file=args.output_file,
        format=args.format,
        mode=args.mode,
        max_transfers=args.max_transfers,
        line_preference=args.line_preference,
        check_data=args.check_data,
    )


def run_data_check(data_path: str = DATA_FILE_PATH) -> int:
    """Run the data integrity check and print the report. Returns an exit code."""
    try:
        data = load_subway_data(data_path)
    except DataLoadError as exc:
        print(f"Error: {exc}")
        return 1
    checker = DataIntegrityChecker(data)
    valid = checker.check_all()
    print(checker.report())
    print("Result: " + ("PASSED" if valid else "FAILED"))
    return 0 if valid else 1


class CLISession:
    """Interactive session that accepts queries until the user quits."""

    def __init__(self, service: SubwayService, options: CommandLineOptions) -> None:
        self.service = service
        self.options = options
        self.query_count = 0
        self.is_running = False

    def _render(self, result: QueryResult) -> str:
        if self.options.format == "json":
            return render_json(result.query, result.route, result.summary, result.notes)
        return render_text(result.query, result.route, result.summary, result.notes)

    def process(self, text: str) -> bool:
        """Handle one query line. Returns True if it succeeded."""
        try:
            result = self.service.query(
                text,
                mode=self.options.mode,
                max_transfers=self.options.max_transfers,
                line_preference=self.options.line_preference,
            )
        except QueryError as exc:
            print(f"Error: {exc}")
            return False
        except Exception as exc:  # path or fare calculation failure
            print(f"Error: unexpected failure while calculating the route: {exc}")
            return False

        try:
            content = self._render(result)
        except Exception as exc:
            print(f"Error: unable to render the result: {exc}")
            return False

        print(content)
        if self.options.output_file:
            try:
                write_report(content, self.options.output_file, append=self.query_count > 0)
                print(f"Result written to {self.options.output_file}")
            except OSError as exc:
                print(f"Error: cannot write output file: {exc}")
        self.query_count += 1
        return True

    def run(self) -> int:
        """Main loop: prompt, query, repeat until quit or end of input."""
        print("Beijing Subway Fare Calculation System")
        print("Enter 'Starting Station; Ending Station' (or 'quit' to exit).")
        self.is_running = True
        while self.is_running:
            try:
                line = input("Query> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.lower() in EXIT_WORDS:
                break
            self.process(stripped)
        self.is_running = False
        print(f"Session ended after {self.query_count} successful query(s).")
        return 0


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    options = parse_args(argv)
    if options.check_data:
        return run_data_check()
    try:
        service = SubwayService()
    except DataLoadError as exc:
        print(f"Error: {exc}")
        return 1
    session = CLISession(service, options)
    return session.run()


if __name__ == "__main__":
    sys.exit(main())
