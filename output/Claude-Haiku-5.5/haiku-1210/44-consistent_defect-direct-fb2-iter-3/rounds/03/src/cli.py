"""Command-line interface of the Beijing Subway fare calculation system."""

import argparse
import json
import sys

from data_loader import DATA_FILE_PATH, load_subway_data
from data_check import check_data
from fare_calculator import Sum_money
from path_report import build_query_result, format_json, format_text
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig, ShortestPath
from subway_network import StationResolutionError, SubwayNetwork

FORMAT_ERROR_MSG = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_WORDS = ("q", "quit", "exit")


class QueryError(Exception):
    """A user-facing error raised while processing a query."""


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Beijing Subway fare calculation system (CLI)")
    parser.add_argument("--output_file", default=None,
                        help="export query results to this file")
    parser.add_argument("--format", dest="fmt", choices=("text", "json"), default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser.parse_args(argv)


def parse_query(text) -> tuple:
    """Split 'Starting Station; Ending Station' input into two station names."""
    if text is None:
        raise QueryError(FORMAT_ERROR_MSG)
    normalized = text.strip().replace("；", ";").replace("，", ",").replace(";", ",")
    parts = [p.strip() for p in normalized.split(",")]
    if len(parts) != 2 or not all(parts):
        raise QueryError(FORMAT_ERROR_MSG)
    return parts[0], parts[1]


class SubwayQueryCLI:
    """Interactive query loop with continuous querying and error handling."""

    def __init__(self, network, mode, max_transfers=None, line_preference=None,
                 output_file=None, fmt="text", input_fn=input, output=None):
        self.network = network
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = [line_preference] if line_preference else []
        self.output_file = output_file
        self.fmt = fmt
        self.input_fn = input_fn
        self.out = output or sys.stdout
        self.results = []

    def _print(self, text=""):
        print(text, file=self.out)

    # ----- query processing --------------------------------------------------
    def _resolve(self, raw, label):
        try:
            official, exact = self.network.resolve_station(raw)
        except StationResolutionError:
            raise QueryError(f"{label} station '{raw}' does not exist, please check the station name")
        if not exact:
            self._print(f"Note: {label.lower()} station '{raw}' matched to nearest station '{official}'")
        return official

    def run_query(self, text) -> dict:
        """Process one 'Start; End' query and return the structured result."""
        start_raw, end_raw = parse_query(text)
        start = self._resolve(start_raw, "Starting")
        end = self._resolve(end_raw, "Ending")
        if start == end:
            raise QueryError("Starting station cannot be the same as the ending station")

        try:
            config = PathfindingConfig(self.mode, self.max_transfers, self.preferred_lines)
            sp = ShortestPath(self.network.graph, self.network.number_of(start), config)
        except ValueError as exc:
            raise QueryError(f"Path calculation failed: {exc}")

        dst = self.network.number_of(end)
        if not sp.has_path(dst):
            raise QueryError(f"No route found from '{start}' to '{end}' under the current constraints")

        nodes, edges = sp.path_with_edges(dst)
        transfers = sp.get_transfer_count(dst)
        total = sum(e.weight for e in edges)
        try:
            fare = Sum_money(total)
        except (TypeError, ValueError) as exc:
            raise QueryError(f"Fare calculation failed: {exc}")

        return build_query_result(self.network, start, end, config, nodes, edges, transfers, fare)

    def _emit(self, result):
        self._print(format_json(result) if self.fmt == "json" else format_text(result))
        if self.output_file:
            self.results.append(result)
            self._write_output()

    def _write_output(self):
        try:
            with open(self.output_file, "w", encoding="utf-8") as f:
                if self.fmt == "json":
                    json.dump(self.results, f, ensure_ascii=False, indent=2)
                    f.write("\n")
                else:
                    separator = "\n" + "-" * 60 + "\n"
                    f.write(separator.join(format_text(r) for r in self.results) + "\n")
        except OSError as exc:
            self._print(f"Warning: could not write output file '{self.output_file}': {exc}")

    def run_loop(self):
        """Continuously read queries until the user quits or input ends."""
        self._print("Beijing Subway Fare Calculator")
        self._print("Enter a route as 'Starting Station; Ending Station' (or 'q' to quit).")
        while True:
            try:
                line = self.input_fn("> ")
            except (EOFError, KeyboardInterrupt):
                self._print("")
                break
            if line is None:
                break
            stripped = line.strip()
            if stripped.lower() in EXIT_WORDS:
                break
            if not stripped:
                continue
            try:
                self._emit(self.run_query(stripped))
            except QueryError as exc:
                self._print(f"Error: {exc}")
            except Exception as exc:  # keep the loop alive on unexpected failures
                self._print(f"Unexpected error while processing query: {exc}")
        self._print("Goodbye.")


def main(argv=None) -> int:
    args = parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except (OSError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = check_data(data)
        print(report.to_text())
        return 0 if report.ok else 1

    if args.max_transfers is not None and args.max_transfers < 0:
        print("Error: --max_transfers must be non-negative", file=sys.stderr)
        return 2

    try:
        network = SubwayNetwork(data)
    except (KeyError, TypeError, ValueError) as exc:
        print(f"Error: failed to build subway network: {exc}", file=sys.stderr)
        return 1

    if args.line_preference and args.line_preference not in network.line_names:
        print(f"Warning: line preference '{args.line_preference}' is not a known line", file=sys.stderr)

    cli = SubwayQueryCLI(
        network,
        mode=args.mode,
        max_transfers=args.max_transfers,
        line_preference=args.line_preference,
        output_file=args.output_file,
        fmt=args.fmt,
    )
    cli.run_loop()
    return 0
