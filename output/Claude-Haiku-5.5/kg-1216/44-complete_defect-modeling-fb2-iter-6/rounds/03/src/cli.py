"""Command-line interface for the Beijing Subway fare calculation system.

Usage examples::

    python src/main.py
    python src/main.py --format json --mode least_transfer
    python src/main.py --output_file result.json --format json
    python src/main.py --check_data
"""

import argparse

from data_loader import DATA_FILE_PATH
from data_manager import SubwayNetwork
from pathfinding import MODES, PathfindingConfig, ShortestPath
from report import PathReport

INPUT_FORMAT_HINT = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_COMMANDS = ("quit", "exit", "q")
OUTPUT_FORMATS = ("text", "json")


def _non_negative_int(text):
    try:
        value = int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: '{text}'") from exc
    if value < 0:
        raise argparse.ArgumentTypeError("value must be non-negative")
    return value


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (shortest path + fare).")
    parser.add_argument("--output_file", default=None,
                        help="write the result of each query to this file (overwritten per query)")
    parser.add_argument("--format", choices=OUTPUT_FORMATS, default="text",
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", choices=MODES, default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), e.g. 'Line 1' or 'Line 1,Line 2'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity checks and exit")
    return parser


def parse_line_preference(text):
    """Split a comma-separated line preference string into a list of names."""
    if not text:
        return []
    return [part.strip() for part in text.split(",") if part.strip()]


def parse_query(text):
    """Split a 'Starting Station; Ending Station' string.

    Returns:
        (start, end) as stripped strings.

    Raises:
        ValueError: If the input does not follow the required format.
    """
    if text.count(";") != 1:
        raise ValueError(INPUT_FORMAT_HINT)
    start, end = [part.strip() for part in text.split(";")]
    if not start or not end:
        raise ValueError(INPUT_FORMAT_HINT)
    return start, end


class CommandLineInterface:
    """Interactive, continuous query loop.

    Attributes:
        network: The SubwayNetwork used for queries.
        config: The PathfindingConfig applied to every query.
        fmt: Output format, 'text' or 'json'.
        output_file: Optional path where each result is also saved.
        running: True while the query loop is active.
    """

    def __init__(self, network, config, fmt="text", output_file=None,
                 input_func=input, output_func=print):
        self.network = network
        self.config = config
        self.fmt = fmt
        self.output_file = output_file
        self.input_func = input_func
        self.output_func = output_func
        self.running = False

    def run(self) -> int:
        """Run the query loop until the user quits. Returns an exit code."""
        self.running = True
        self.output_func("Beijing Subway fare calculator. Enter 'Starting Station; Ending Station'.")
        self.output_func("Type 'quit' to exit.")
        while self.running:
            try:
                raw = self.input_func("Query> ")
            except (EOFError, KeyboardInterrupt):
                self.output_func("")
                break
            text = raw.strip()
            if not text:
                continue
            if text.lower() in EXIT_COMMANDS:
                break
            self.handle_query(text)
        self.running = False
        return 0

    def handle_query(self, text) -> bool:
        """Validate, compute and display one query. Returns True on success."""
        try:
            start_raw, end_raw = parse_query(text)
        except ValueError as exc:
            self.output_func(str(exc))
            return False

        start = self.network.resolve_station(start_raw)
        if start is None:
            self.output_func(f"Starting station '{start_raw}' does not exist, "
                             f"please check the station name")
            return False
        end = self.network.resolve_station(end_raw)
        if end is None:
            self.output_func(f"Ending station '{end_raw}' does not exist, "
                             f"please check the station name")
            return False
        if start == end:
            self.output_func("Starting station cannot be the same as the ending station")
            return False

        try:
            searcher = ShortestPath(self.network.graph, self.network.number_of(start), self.config)
            target = self.network.number_of(end)
            if not searcher.has_path_to(target):
                self.output_func(f"No route found from '{start}' to '{end}' "
                                 f"under the current settings")
                return False
            nodes, edges = searcher.path_with_edges(target)
        except Exception as exc:  # defensive: path calculation failure
            self.output_func(f"Path calculation error: {exc}")
            return False

        try:
            names = [self.network.name_of(n) for n in nodes]
            report = PathReport(start, end, self.config.mode, names, edges)
            content = report.render(self.fmt)
        except Exception as exc:  # fare / report generation failure
            self.output_func(f"Fare calculation error: {exc}")
            return False

        self.output_func(content)

        if self.output_file:
            try:
                report.save(self.output_file, self.fmt)
                self.output_func(f"Result saved to {self.output_file}")
            except OSError as exc:
                self.output_func(f"Could not write output file '{self.output_file}': {exc}")
                return False
        return True


def main(argv=None) -> int:
    """Entry point. Parses arguments, loads data and runs the CLI.

    Returns:
        Process exit code (0 on success).
    """
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        network = SubwayNetwork.from_file(DATA_FILE_PATH)
    except (OSError, ValueError) as exc:
        print(f"Failed to load subway data: {exc}")
        return 1

    if args.check_data:
        checker = network.check_integrity()
        print(checker.report())
        return 0 if checker.is_valid else 1

    preferred = parse_line_preference(args.line_preference)
    if preferred:
        known_lines = {c["line"] for c in network.data["connections"]}
        for line in preferred:
            if line not in known_lines:
                print(f"Warning: line preference '{line}' is not a known line")

    try:
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                                   preferred_lines=preferred)
    except ValueError as exc:
        print(f"Invalid configuration: {exc}")
        return 2

    cli = CommandLineInterface(network, config, fmt=args.format, output_file=args.output_file)
    return cli.run()
