"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import json
import re
import sys

from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from data_manager import check_integrity
from network import StationNotFoundError, SubwayNetwork
from pathfinding import MODES, NoPathError, PathfindingConfig, find_route
from route_reporter import PathReporter

# Accepts ';' or ',' (ASCII or full-width) as the separator.
SEPARATOR_PATTERN = re.compile(r"[;,\uff1b\uff0c]")
QUIT_WORDS = {"q", "quit", "exit"}
FORMAT_ERROR = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class InputFormatError(ValueError):
    """Raised when the query string does not match 'Start; End'."""


class LogicError(ValueError):
    """Raised for logically invalid queries (e.g. identical stations)."""


def parse_query(text):
    """Split 'Starting Station; Ending Station' into two stripped names."""
    parts = SEPARATOR_PATTERN.split(text)
    if len(parts) != 2:
        raise InputFormatError(FORMAT_ERROR)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(FORMAT_ERROR)
    return start, end


def build_parser():
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation system (CLI).",
    )
    parser.add_argument("--output_file", default=None,
                        help="file to export query results to")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=MODES, default="comprehensive",
                        help="path query mode (default: comprehensive)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line, e.g. 'Line 1' (comma-separated for several)")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser


def resolve_line_preferences(raw, network):
    """Map user-entered preferred line names onto official line names."""
    if not raw:
        return []
    result = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        candidate = f"Line {part}" if part.isdigit() else part
        match = next(
            (line for line in network.line_names if line.lower() == candidate.lower()),
            None,
        )
        if match is None:
            print(f"Warning: line preference '{part}' is not a known line and is ignored")
        elif match not in result:
            result.append(match)
    return result


class FareQueryCLI:
    """Interactive query loop with validation, reporting and file export."""

    def __init__(self, network, options, preferred_lines):
        self.network = network
        self.reporter = PathReporter(network)
        self.mode = options.mode
        self.max_transfers = options.max_transfers
        self.output_format = options.format
        self.output_file = options.output_file
        self.preferred_lines = preferred_lines
        self._texts = []      # rendered text reports of this session
        self._records = []    # JSON-ready dicts of this session

    # ------------------------------------------------------------ validation
    def _resolve(self, raw, role):
        try:
            return self.network.resolve(raw)
        except StationNotFoundError:
            raise StationNotFoundError(
                f"{role} station '{raw}' does not exist, please check the station name"
            ) from None

    # ----------------------------------------------------------------- query
    def process_query(self, text):
        """Run one query and return the rendered report string."""
        start_raw, end_raw = parse_query(text)
        start, start_exact = self._resolve(start_raw, "Starting")
        end, end_exact = self._resolve(end_raw, "Ending")

        notes = []
        if not start_exact:
            notes.append(f"Note: '{start_raw}' matched to nearest station '{start}'")
        if not end_exact:
            notes.append(f"Note: '{end_raw}' matched to nearest station '{end}'")
        if start == end:
            raise LogicError("Starting station cannot be the same as the ending station")

        config = PathfindingConfig(
            mode=self.mode,
            max_transfers=self.max_transfers,
            preferred_lines=self.preferred_lines,
        )
        try:
            route = find_route(
                self.network.graph,
                self.network.station_number(start),
                self.network.station_number(end),
                config,
            )
        except NoPathError:
            raise
        except Exception as exc:
            raise RuntimeError(f"path calculation failed: {exc}") from exc

        query = {
            "start": start,
            "end": end,
            "mode": self.mode,
            "max_transfers": self.max_transfers,
            "line_preference": list(self.preferred_lines),
        }
        try:
            summary = self.reporter.summary(route)
        except Exception as exc:
            raise RuntimeError(f"fare calculation failed: {exc}") from exc

        text_report = self.reporter.to_text(query, route, summary, notes)
        record = self.reporter.to_dict(query, route, summary)
        record["notes"] = notes
        self._texts.append(text_report)
        self._records.append(record)
        if self.output_format == "json":
            return json.dumps(record, ensure_ascii=False, indent=2)
        return text_report

    # ---------------------------------------------------------------- export
    def export(self):
        """Write all session results to the output file (if configured)."""
        if not self.output_file:
            return
        try:
            with open(self.output_file, "w", encoding="utf-8") as fh:
                if self.output_format == "json":
                    json.dump(self._records, fh, ensure_ascii=False, indent=2)
                else:
                    fh.write("\n\n".join(self._texts) + "\n")
        except OSError as exc:
            print(f"Error: unable to write output file '{self.output_file}': {exc}")

    # ------------------------------------------------------------------ loop
    def run(self, input_func=input, out=print):
        out("Beijing Subway Fare Calculator")
        out("Enter 'Starting Station; Ending Station' (or 'quit' to exit).")
        while True:
            try:
                raw = input_func("> ")
            except (EOFError, KeyboardInterrupt):
                out("")
                break
            text = raw.strip()
            if not text:
                continue
            if text.lower() in QUIT_WORDS:
                break
            try:
                out(self.process_query(text))
                self.export()
            except (InputFormatError, StationNotFoundError, LogicError,
                    NoPathError, RuntimeError) as exc:
                out(f"Error: {exc}")
            except Exception as exc:  # defensive: keep the session alive
                out(f"Unexpected error: {exc}")
        self.export()


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = check_integrity(data)
        print(report.format())
        return 0 if report.is_ok else 1

    if args.max_transfers is not None and args.max_transfers < 0:
        print("Error: --max_transfers must be non-negative", file=sys.stderr)
        return 2

    try:
        network = SubwayNetwork.from_data(data)
    except (KeyError, TypeError, ValueError) as exc:
        print(f"Error: invalid subway data: {exc}", file=sys.stderr)
        return 1

    preferred = resolve_line_preferences(args.line_preference, network)
    cli = FareQueryCLI(network, args, preferred)
    cli.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
