"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import json
import sys

from data_loader import DataLoadError
from network import SubwayNetwork, UnknownStationError
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig
from route_planner import FareCalculationError, PathNotFoundError, plan_route
from visualization import build_json_report, format_text_report

EXIT_WORDS = ("quit", "exit", "q")
PROMPT = "Enter query as 'Starting Station; Ending Station' (or 'quit' to exit): "
FORMAT_ERROR = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class InputFormatError(ValueError):
    """Raised when a query string does not follow the expected format."""


def non_negative_int(value):
    """argparse type: a non-negative integer."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: '{value}'") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value must be non-negative")
    return number


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI)."
    )
    parser.add_argument("--output_file", default=None,
                        help="Write query results to this file.")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="Output format: text or json (default: text).")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="Path query mode (default: shortest_distance).")
    parser.add_argument("--max_transfers", type=non_negative_int, default=None,
                        help="Maximum number of allowed transfers.")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line(s), e.g. \"Line 1\" (comma separated for several).")
    parser.add_argument("--check_data", action="store_true",
                        help="Run data integrity checks and exit.")
    return parser.parse_args(argv)


def resolve_line_preference(text, network):
    """Convert a comma-separated preference string into canonical line names.

    Raises:
        ValueError: If a line name is unknown.
    """
    if not text:
        return []
    preferred = []
    for part in str(text).split(","):
        part = part.strip()
        if not part:
            continue
        canonical = network.find_line(part)
        if canonical is None:
            known = ", ".join(network.all_lines())
            raise ValueError(f"Unknown line '{part}'. Known lines: {known}")
        if canonical not in preferred:
            preferred.append(canonical)
    return preferred


def parse_query(text):
    """Split a query into (starting station, ending station).

    Accepts "Start; End" (preferred) or "Start, End".

    Raises:
        InputFormatError: If the format is incorrect.
    """
    text = text.strip()
    if ";" in text:
        parts = text.split(";")
    elif "," in text:
        parts = text.split(",")
    else:
        raise InputFormatError(FORMAT_ERROR)
    if len(parts) != 2:
        raise InputFormatError(FORMAT_ERROR)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(FORMAT_ERROR)
    return start, end


def run_integrity_check(network):
    """Print integrity check results. Returns 1 if any error was found, else 0."""
    issues = network.check_integrity()
    for issue in issues:
        print(issue)
    errors = [issue for issue in issues if issue.startswith("ERROR")]
    print(f"Integrity check finished: {len(errors)} error(s), "
          f"{sum(1 for i in issues if i.startswith('WARNING'))} warning(s).")
    return 1 if errors else 0


class SubwayQueryCLI:
    """Interactive, continuous query loop."""

    def __init__(self, network, config, output_file=None, output_format="text",
                 input_func=input, output_func=print):
        self.network = network
        self.config = config
        self.output_file = output_file
        self.output_format = output_format
        self._input = input_func
        self._print = output_func
        self._json_records = []

    def run(self):
        """Run the query loop until the user quits. Returns the exit code."""
        self._print("Beijing Subway Fare Calculation System")
        self._print("Type 'Starting Station; Ending Station' to query. Type 'quit' to exit.")
        while True:
            try:
                raw = self._input(PROMPT)
            except (EOFError, KeyboardInterrupt):
                self._print("")
                break
            text = raw.strip()
            if not text:
                continue
            if text.lower() in EXIT_WORDS:
                break
            self.process_query(text)
        self._print("Goodbye.")
        return 0

    def process_query(self, text):
        """Handle one query, printing errors instead of raising.

        Returns:
            True if the query succeeded, False otherwise.
        """
        try:
            self.answer_query(text)
            return True
        except InputFormatError as exc:
            self._print(f"Error: {exc}")
        except UnknownStationError as exc:
            self._print(f"Error: {exc}")
        except PathNotFoundError as exc:
            self._print(f"Error: {exc}")
        except FareCalculationError as exc:
            self._print(f"Error: {exc}")
        except ValueError as exc:
            self._print(f"Error: {exc}")
        except Exception as exc:  # Defensive: keep the loop alive.
            self._print(f"Unexpected error while processing query: {exc}")
        return False

    def answer_query(self, text):
        """Resolve stations, compute the route, print and optionally save the result."""
        start_raw, end_raw = parse_query(text)
        start = self.network.resolve_station(start_raw, "Starting station")
        end = self.network.resolve_station(end_raw, "Ending station")
        for resolved, raw in ((start, start_raw), (end, end_raw)):
            if resolved.match_type == "nearest":
                self._print(f"Note: '{raw}' was matched to the nearest station '{resolved.name}'.")
        if start.name == end.name:
            raise ValueError("Starting station cannot be the same as the ending station")

        route = plan_route(self.network, start.name, end.name, self.config)
        text_block = format_text_report(route)
        report = build_json_report(route)

        if self.output_format == "json":
            self._print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            self._print(text_block)

        if self.output_file:
            self._save(text_block, report)
        return route

    def _save(self, text_block, report):
        try:
            if self.output_format == "json":
                self._json_records.append(report)
                with open(self.output_file, "w", encoding="utf-8") as handle:
                    json.dump(self._json_records, handle, ensure_ascii=False, indent=2)
            else:
                with open(self.output_file, "a", encoding="utf-8") as handle:
                    handle.write(text_block + "\n\n")
        except OSError as exc:
            self._print(f"Error: could not write output file: {exc}")


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    args = parse_args(argv)

    try:
        network = SubwayNetwork()
    except (DataLoadError, ValueError, KeyError, TypeError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_integrity_check(network)

    try:
        preferred = resolve_line_preference(args.line_preference, network)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    cli = SubwayQueryCLI(network, config, output_file=args.output_file,
                         output_format=args.format)
    return cli.run()
