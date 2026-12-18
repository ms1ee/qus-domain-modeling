"""Command-line interface: argument parsing, input validation and the query loop."""

from __future__ import annotations

import argparse
import difflib
import sys

from data_loader import DATA_FILE_PATH, load_subway_data
from data_manager import DataIntegrityChecker
from network import SubwayNetwork
from path_report import (
    FORMAT_JSON,
    FORMAT_TEXT,
    SUPPORTED_FORMATS,
    build_summary,
    export_report,
    format_json,
    format_text,
)
from pathfinding import (
    MODE_SHORTEST_DISTANCE,
    VALID_MODES,
    PathfindingConfig,
    PathNotFoundError,
)

EXIT_WORDS = {"q", "quit", "exit"}
FORMAT_ERROR_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class InputFormatError(ValueError):
    """Raised when a query does not follow the 'Start; End' format."""


class StationResolutionError(ValueError):
    """Raised when a station name cannot be matched to an official station."""


def _normalize(name):
    """Normalization used for lenient station-name matching (case/space insensitive)."""
    return "".join(name.split()).lower()


def parse_query(text):
    """Split 'Starting Station; Ending Station' into two raw station names."""
    cleaned = text.strip().replace("\uff1b", ";")  # accept full-width semicolon too
    parts = cleaned.split(";")
    if len(parts) != 2:
        raise InputFormatError(FORMAT_ERROR_MESSAGE)
    origin, destination = parts[0].strip(), parts[1].strip()
    if not origin or not destination:
        raise InputFormatError(FORMAT_ERROR_MESSAGE)
    return origin, destination


def resolve_station(network, raw_name, role):
    """Return the official station name for ``raw_name`` or raise StationResolutionError."""
    name = raw_name.strip()
    if network.has_station(name):
        return name
    index = {_normalize(station): station for station in network.station_names()}
    official = index.get(_normalize(name))
    if official is not None:
        return official
    message = f"{role} station '{name}' does not exist, please check the station name"
    suggestions = difflib.get_close_matches(name, network.station_names(), n=3, cutoff=0.5)
    if suggestions:
        message += f". Did you mean: {', '.join(suggestions)}?"
    raise StationResolutionError(message)


def parse_line_preference(value, network):
    """Parse a comma-separated line preference string into official line names."""
    if not value:
        return []
    known = network.all_lines()
    index = {_normalize(line): line for line in known}
    result = []
    for raw in value.split(","):
        raw = raw.strip()
        if not raw:
            continue
        official = raw if raw in known else index.get(_normalize(raw))
        if official is None:
            raise ValueError(f"Unknown line '{raw}' in --line_preference")
        if official not in result:
            result.append(official)
    return result


class SubwayCLI:
    """Interactive query loop supporting continuous queries."""

    def __init__(self, network, config, output_format=FORMAT_TEXT, output_file=None):
        self.network = network
        self.config = config
        self.output_format = output_format
        self.output_file = output_file

    def process_query(self, text):
        """Validate a raw query string and return its PathSummary."""
        raw_origin, raw_destination = parse_query(text)
        origin = resolve_station(self.network, raw_origin, "Starting")
        destination = resolve_station(self.network, raw_destination, "Ending")
        if origin == destination:
            raise ValueError("Starting station cannot be the same as the ending station")
        return build_summary(self.network, origin, destination, self.config)

    def handle(self, text):
        """Run one query and print/export the result. Returns True on success."""
        try:
            summary = self.process_query(text)
        except (InputFormatError, StationResolutionError, ValueError) as exc:
            print(f"Error: {exc}")
            return False
        except PathNotFoundError as exc:
            print(f"Path error: {exc}")
            return False
        except Exception as exc:  # defensive: fare/path computation failures
            print(f"Unexpected error while calculating the route: {exc}")
            return False

        if self.output_format == FORMAT_JSON:
            print(format_json(summary))
        else:
            print(format_text(summary))

        if self.output_file:
            try:
                export_report(summary, self.output_file, self.output_format, append=True)
                print(f"Result saved to {self.output_file}")
            except OSError as exc:
                print(f"Warning: could not write output file: {exc}")
        return True

    def run(self):
        """Run the continuous query loop until the user quits."""
        print("Beijing Subway fare calculator")
        print("Enter 'Starting Station; Ending Station' to query, or 'q' to quit.")
        while True:
            try:
                text = input("> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if text.strip().lower() in EXIT_WORDS:
                break
            if not text.strip():
                continue
            self.handle(text)
        return 0


def build_arg_parser():
    parser = argparse.ArgumentParser(description="Beijing Subway fare calculation system")
    parser.add_argument("--output_file", default=None,
                        help="Export query results to this file (appended per query)")
    parser.add_argument("--format", dest="output_format", choices=list(SUPPORTED_FORMATS),
                        default=FORMAT_TEXT, help="Output format: text or json (JSON Lines in file)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_SHORTEST_DISTANCE,
                        help="Path query mode")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line(s), e.g. 'Line 1' or 'Line 1,Line 2'")
    parser.add_argument("--check_data", action="store_true",
                        help="Run the data integrity check and exit")
    parser.add_argument("--data_file", default=DATA_FILE_PATH, help=argparse.SUPPRESS)
    return parser


def main(argv=None):
    """CLI entry point. Returns a process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        data = load_subway_data(args.data_file)
        network = SubwayNetwork.from_data(data)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = DataIntegrityChecker(network).run()
        print(report.render())
        return 0 if report.is_ok else 1

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")
    try:
        preferred = parse_line_preference(args.line_preference, network)
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except ValueError as exc:
        parser.error(str(exc))
        return 2

    cli = SubwayCLI(network, config, args.output_format, args.output_file)
    return cli.run()
