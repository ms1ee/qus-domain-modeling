"""Command-line interface: argument parsing, input validation, continuous query loop, output."""

import argparse
import json
import sys

from data_loader import DATA_FILE_PATH
from errors import (
    DataLoadError,
    FareCalculationError,
    InputFormatError,
    LogicalInputError,
    PathCalculationError,
    PathNotFoundError,
    StationNotFoundError,
    SubwayError,
)
from path_report import format_json, format_text
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES
from query_service import QueryService
from subway_network import SubwayNetwork

PROMPT = "Enter query as 'Starting Station; Ending Station' (or 'quit' to exit): "
EXIT_WORDS = ("quit", "exit", "q")
FORMAT_ERROR_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation system (Dijkstra-based route search).",
    )
    parser.add_argument("--output_file", default=None,
                        help="export query results to this file")
    parser.add_argument("--format", dest="output_format", choices=("text", "json"), default="text",
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def parse_query(text):
    """Split 'Starting Station; Ending Station' into two raw names.

    Raises:
        InputFormatError: if the input does not contain exactly two non-empty parts.
    """
    if not isinstance(text, str):
        raise InputFormatError(FORMAT_ERROR_MESSAGE)
    parts = text.replace("；", ";").split(";")
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise InputFormatError(FORMAT_ERROR_MESSAGE)
    return parts[0].strip(), parts[1].strip()


def validate_stations(network, start_raw, end_raw):
    """Standardize station names and check existence and logical validity.

    Returns:
        (start_name, end_name) using official station names.
    """
    start = network.standardize_station(start_raw)
    if start is None:
        raise StationNotFoundError(
            f"Starting station '{start_raw}' does not exist, please check the station name")
    end = network.standardize_station(end_raw)
    if end is None:
        raise StationNotFoundError(
            f"Ending station '{end_raw}' does not exist, please check the station name")
    if start == end:
        raise LogicalInputError("Starting station cannot be the same as the ending station")
    return start, end


class SubwayFareApp:
    """Interactive application: runs queries in a loop and writes results to stdout and files."""

    def __init__(self, network, output_format="text", mode=MODE_SHORTEST_DISTANCE,
                 output_file=None, max_transfers=None, preferred_lines=None,
                 input_func=input, output_func=print):
        self.network = network
        self.output_format = output_format
        self.mode = mode
        self.output_file = output_file
        self.service = QueryService(network, max_transfers, preferred_lines)
        self.session_results = []
        self._input = input_func
        self._output = output_func

    def handle_query(self, text) -> dict:
        """Process one 'Start; End' query line. Returns the result and reports it."""
        start_raw, end_raw = parse_query(text)
        start, end = validate_stations(self.network, start_raw, end_raw)
        result = self.service.query(start, end, self.mode)
        self.session_results.append(result)
        if self.output_format == "json":
            self._output(format_json(result))
        else:
            self._output(format_text(result))
        if self.output_file:
            self._write_output_file()
        return result

    def _write_output_file(self):
        """Write all session results to the output file (text or JSON array)."""
        try:
            if self.output_format == "json":
                content = "[\n" + ",\n".join(format_json(r) for r in self.session_results) + "\n]\n"
            else:
                content = "\n\n".join(format_text(r) for r in self.session_results) + "\n"
            with open(self.output_file, "w", encoding="utf-8") as handle:
                handle.write(content)
        except OSError as exc:
            self._output(f"Warning: could not write output file '{self.output_file}': {exc}")

    def run(self) -> int:
        """Run the continuous query loop until the user quits or input ends."""
        while True:
            try:
                line = self._input(PROMPT)
            except (EOFError, KeyboardInterrupt):
                self._output("")
                break
            if line is None:
                break
            stripped = line.strip()
            if stripped.lower() in EXIT_WORDS:
                break
            if not stripped:
                continue
            try:
                self.handle_query(stripped)
            except InputFormatError as exc:
                self._output(f"Error: {exc}")
            except (StationNotFoundError, LogicalInputError) as exc:
                self._output(f"Error: {exc}")
            except PathNotFoundError as exc:
                self._output(f"Error: {exc}")
            except PathCalculationError as exc:
                self._output(f"Path calculation error: {exc}")
            except FareCalculationError as exc:
                self._output(f"Fare calculation error: {exc}")
            except SubwayError as exc:
                self._output(f"Error: {exc}")
            except Exception as exc:  # keep the loop alive on unexpected failures
                self._output(f"Unexpected error: {exc}")
        return 0


def print_integrity_report(network, output=print) -> int:
    """Print the data integrity report. Returns 1 if errors were found, else 0."""
    errors, warnings = network.check_integrity()
    output("Beijing Subway data integrity check")
    output(f"  Stations: {len(network.station_to_number)}")
    output(f"  Connections: {len(network.graph.edges())}")
    output(f"  Lines: {len(network.known_lines())}")
    output(f"  Errors: {len(errors)}")
    for message in errors:
        output(f"    [ERROR] {message}")
    output(f"  Warnings: {len(warnings)}")
    for message in warnings:
        output(f"    [WARN] {message}")
    if not errors:
        output("Result: data passed the integrity check (no errors).")
    else:
        output("Result: data integrity check failed.")
    return 1 if errors else 0


def main(argv=None) -> int:
    """Program entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        network = SubwayNetwork(data_path=DATA_FILE_PATH)
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return print_integrity_report(network)

    if args.max_transfers is not None and args.max_transfers < 0:
        print("Error: --max_transfers cannot be negative", file=sys.stderr)
        return 2

    preferred_lines = []
    if args.line_preference:
        matched = network.match_line(args.line_preference)
        if matched is None:
            print(f"Error: line preference '{args.line_preference}' is not a known subway line. "
                  f"Known lines: {', '.join(network.known_lines())}", file=sys.stderr)
            return 2
        preferred_lines = [matched]

    app = SubwayFareApp(
        network,
        output_format=args.output_format,
        mode=args.mode,
        output_file=args.output_file,
        max_transfers=args.max_transfers,
        preferred_lines=preferred_lines,
    )
    return app.run()
