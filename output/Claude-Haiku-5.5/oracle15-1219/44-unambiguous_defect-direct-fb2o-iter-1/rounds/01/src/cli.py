"""Command-line interface: argument parsing, input validation, queries and export."""

import argparse
import json
import re
import sys

from data_loader import DATA_FILE_PATH, load_subway_data
from models import (
    InputFormatError,
    InvalidQueryError,
    RouteNotFoundError,
    StationNotFoundError,
    SubwayDataError,
    SubwayError,
)
from path_report import SEPARATOR, build_summary, format_json, format_text
from pathfinding import (
    MODE_SHORTEST_DISTANCE,
    VALID_MODES,
    PathfindingConfig,
    ShortestPath,
)
from subway_network import SubwayNetwork

# Accepted separators between starting and ending station.
QUERY_SEPARATOR_PATTERN = re.compile(r"[;,，]")
EXIT_WORDS = {"q", "quit", "exit"}
HELP_WORDS = {"help", "?"}

HELP_TEXT = """Commands:
  <Starting Station>; <Ending Station>   query a route (',' also accepted as separator)
  help                                   show this help
  q / quit / exit                        leave the program"""


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        prog="beijing_subway_fare",
        description="Beijing Subway fare calculation system (Dijkstra-based route search).",
    )
    parser.add_argument("--output_file", default=None,
                        help="export query results to this file")
    parser.add_argument("--format", dest="output_format", choices=("text", "json"), default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name(s), comma separated, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser.parse_args(argv)


def _non_negative_int(value):
    """argparse type: non-negative integer."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer: '{value}'") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value must be non-negative")
    return number


def parse_query(text):
    """Split a user query 'Starting Station; Ending Station' into two raw names.

    Raises:
        InputFormatError: if the input does not contain exactly two non-empty parts.
    """
    if text is None or not text.strip():
        raise InputFormatError("Input is empty, please use 'Starting Station; Ending Station' format")
    parts = QUERY_SEPARATOR_PATTERN.split(text)
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise InputFormatError("Input format incorrect, please use 'Starting Station; Ending Station' format")
    return parts[0].strip(), parts[1].strip()


def resolve_endpoints(network, start_raw, end_raw):
    """Standardize and verify the station names of a query.

    Returns:
        tuple: (official start name, official end name).

    Raises:
        StationNotFoundError: if a station does not exist.
        InvalidQueryError: if start and end are the same station.
    """
    start = network.resolve_station(start_raw)
    if start is None:
        raise StationNotFoundError(f"Starting station '{start_raw}' does not exist, please check the station name")
    end = network.resolve_station(end_raw)
    if end is None:
        raise StationNotFoundError(f"Ending station '{end_raw}' does not exist, please check the station name")
    if start == end:
        raise InvalidQueryError("Starting station cannot be the same as the ending station")
    return start, end


def build_config(mode, max_transfers, line_preference, network):
    """Create a PathfindingConfig from command-line style settings.

    Raises:
        InvalidQueryError: if a preferred line is unknown.
    """
    preferred = []
    if line_preference:
        preferred = [p.strip() for p in line_preference.split(",") if p.strip()]
    known = set(network.line_names())
    unknown = [p for p in preferred if p not in known]
    if unknown:
        raise InvalidQueryError(f"unknown line(s) in --line_preference: {', '.join(unknown)}")
    try:
        return PathfindingConfig(mode=mode, max_transfers=max_transfers, preferred_lines=preferred)
    except ValueError as exc:
        raise InvalidQueryError(str(exc)) from exc


def run_query(network, config, start_raw, end_raw):
    """Execute one route query and return its summary.

    Raises:
        SubwayError subclasses for invalid input, unknown stations, missing routes
        and fare calculation failures.
    """
    start, end = resolve_endpoints(network, start_raw, end_raw)
    source = network.number_of(start)
    target = network.number_of(end)
    try:
        search = ShortestPath(network.graph, source, config)
    except Exception as exc:  # defensive: unexpected algorithm failure
        raise RouteNotFoundError(f"path calculation failed: {exc}") from exc

    nodes, edges = search.path_with_edges(target)
    if not nodes or nodes[-1] != target:
        hint = ""
        if config.max_transfers is not None:
            hint = f" within {config.max_transfers} transfer(s)"
        raise RouteNotFoundError(f"No route found from '{start}' to '{end}'{hint}")

    query = {
        "start": start,
        "end": end,
        "mode": config.mode,
        "max_transfers": config.max_transfers,
        "line_preference": list(config.preferred_lines),
    }
    return build_summary(network, query, nodes, edges)


class QuerySession:
    """Holds the state of an interactive session: results and export settings."""

    def __init__(self, network, config, output_format="text", output_file=None):
        self.network = network
        self.config = config
        self.output_format = output_format
        self.output_file = output_file
        self.results = []
        self._text_file_started = False

    def run(self, text):
        """Process one query string and return the rendered report."""
        start_raw, end_raw = parse_query(text)
        summary = run_query(self.network, self.config, start_raw, end_raw)
        rendered = format_json(summary) if self.output_format == "json" else format_text(summary)
        self.results.append(summary)
        if self.output_file:
            self._export(rendered)
        return rendered

    def _export(self, rendered):
        """Write the result to the output file (JSON array or appended text)."""
        try:
            if self.output_format == "json":
                with open(self.output_file, "w", encoding="utf-8") as fh:
                    json.dump(self.results, fh, ensure_ascii=False, indent=2)
            else:
                mode = "a" if self._text_file_started else "w"
                with open(self.output_file, mode, encoding="utf-8") as fh:
                    fh.write(rendered + "\n" + SEPARATOR + "\n")
                self._text_file_started = True
        except OSError as exc:
            raise SubwayError(f"cannot write output file '{self.output_file}': {exc}") from exc


def run_data_check(network):
    """Print the integrity report. Returns 1 if errors were found, else 0."""
    issues = network.check_integrity()
    errors = 0
    if not issues:
        print("Data integrity check passed: no issues found.")
    for level, message in issues:
        print(f"[{level}] {message}")
        if level == "ERROR":
            errors += 1
    print(f"Summary: {network.graph.num_nodes} stations, {network.graph.num_edges} connections, "
          f"{len(issues)} issue(s), {errors} error(s).")
    return 1 if errors else 0


def interactive_loop(session, input_fn=input):
    """Run the continuous query loop until the user quits or input ends."""
    print("Beijing Subway Fare Calculator")
    print("Type 'help' for usage, 'q' to quit.")
    while True:
        try:
            line = input_fn("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = line.strip()
        if not text:
            continue
        lowered = text.casefold()
        if lowered in EXIT_WORDS:
            break
        if lowered in HELP_WORDS:
            print(HELP_TEXT)
            continue
        try:
            print(session.run(text))
        except SubwayError as exc:
            print(f"Error: {exc}")
        except Exception as exc:  # keep the session alive on unexpected failures
            print(f"Unexpected error: {exc}")
        print()


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    args = parse_args(argv)
    try:
        data = load_subway_data(DATA_FILE_PATH)
    except SubwayDataError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    network = SubwayNetwork(data)

    if args.check_data:
        return run_data_check(network)

    try:
        config = build_config(args.mode, args.max_transfers, args.line_preference, network)
    except InvalidQueryError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    session = QuerySession(network, config, args.output_format, args.output_file)
    interactive_loop(session)
    return 0
