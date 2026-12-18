"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import re
import sys
from typing import Callable, List, Optional, Tuple

from data_check import check_network
from data_loader import DataLoadError, load_subway_data
from path_report import VALID_FORMATS, format_summary
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES
from query_service import QueryError, QueryService
from subway_network import SubwayNetwork

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
SEPARATOR_PATTERN = re.compile(r"[;,\uff1b\uff0c]")
EXIT_COMMANDS = ("q", "quit", "exit")
HELP_COMMANDS = ("help", "?")
HELP_TEXT = (
    "Enter a query as 'Starting Station; Ending Station' (a comma also works).\n"
    "Type 'help' for this message and 'quit' to exit."
)


class InputFormatError(ValueError):
    """Raised when a query line does not follow the 'Start; End' format."""


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation and route query system."
    )
    parser.add_argument("--output_file", default=None,
                        help="write query results to this file")
    parser.add_argument("--format", dest="format", choices=list(VALID_FORMATS), default="text",
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    parser.add_argument("--query", default=None,
                        help="run one query 'Starting Station; Ending Station' and exit")
    return parser.parse_args(argv)


def parse_station_pair(text: str) -> Tuple[str, str]:
    """Split 'Start; End' input into its two station names.

    Raises:
        InputFormatError: If the input does not contain exactly two non-empty parts.
    """
    parts = [part.strip() for part in SEPARATOR_PATTERN.split(text.strip())]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    return parts[0], parts[1]


class SubwayCLI:
    """Interactive / one-shot query session.

    Args:
        network: Loaded subway network.
        args: Parsed command-line arguments.
        input_func: Function used to read a line (defaults to ``input``).
        output: Stream for normal output (defaults to ``sys.stdout``).
        errors: Stream for error messages (defaults to ``sys.stderr``).
    """

    def __init__(
        self,
        network: SubwayNetwork,
        args: argparse.Namespace,
        input_func: Callable[[str], str] = input,
        output=None,
        errors=None,
    ) -> None:
        self.network = network
        self.args = args
        self.service = QueryService(network)
        self.input_func = input_func
        self.output = output if output is not None else sys.stdout
        self.errors = errors if errors is not None else sys.stderr
        self._file_started = False

    def _print(self, text: str = "") -> None:
        self.output.write(text + "\n")
        self.output.flush()

    def _error(self, text: str) -> None:
        self.errors.write(text + "\n")
        self.errors.flush()

    def run(self) -> int:
        """Run a single query (``--query``) or the interactive loop. Returns an exit code."""
        if self.args.query is not None:
            return 0 if self.handle_input(self.args.query) else 1

        self._print("Beijing Subway fare calculator")
        self._print(HELP_TEXT)
        while True:
            try:
                raw = self.input_func("Query> ")
            except EOFError:
                self._print("")
                return 0
            except KeyboardInterrupt:
                self._print("")
                return 0
            text = raw.strip()
            if not text:
                continue
            if text.lower() in EXIT_COMMANDS:
                return 0
            if text.lower() in HELP_COMMANDS:
                self._print(HELP_TEXT)
                continue
            self.handle_input(text)

    def handle_input(self, text: str) -> bool:
        """Process one 'Start; End' query. Returns True on success."""
        try:
            start_raw, end_raw = parse_station_pair(text)
        except InputFormatError as exc:
            self._error(str(exc))
            return False
        try:
            summary = self.service.query(
                start_raw,
                end_raw,
                mode=self.args.mode,
                max_transfers=self.args.max_transfers,
                line_preference=self.args.line_preference,
            )
        except QueryError as exc:
            self._error(str(exc))
            return False
        except Exception as exc:  # defensive: keep the session alive
            self._error(f"Unexpected error while calculating the route: {exc}")
            return False

        try:
            rendered = format_summary(summary, self.args.format)
        except Exception as exc:
            self._error(f"Failed to format the result: {exc}")
            return False

        self._print(rendered)
        self._print("")
        if self.args.output_file:
            return self._write_output(rendered)
        return True

    def _write_output(self, rendered: str) -> bool:
        """Write a rendered result to the output file (truncating on the first write)."""
        mode = "a" if self._file_started else "w"
        try:
            with open(self.args.output_file, mode, encoding="utf-8") as handle:
                handle.write(rendered + "\n\n")
        except OSError as exc:
            self._error(f"Cannot write output file '{self.args.output_file}': {exc}")
            return False
        self._file_started = True
        return True


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    args = parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        print("Error: --max_transfers must be a non-negative integer", file=sys.stderr)
        return 2

    try:
        data = load_subway_data()
        network = SubwayNetwork(data)
    except (DataLoadError, OSError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = check_network(network, data)
        print(report.format())
        return 0 if report.ok else 1

    if args.line_preference and not network.line_exists(args.line_preference):
        print(
            f"Warning: line '{args.line_preference}' is not a known line; preference has no effect",
            file=sys.stderr,
        )

    session = SubwayCLI(network, args)
    try:
        return session.run()
    except Exception as exc:  # last-resort guard for unexpected failures
        print(f"Error: unexpected failure: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
