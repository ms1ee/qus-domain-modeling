"""Command-line interface: argument parsing, input validation and the query loop."""

import argparse

from .data_checker import DataIntegrityChecker
from .data_loader import DataError, load_subway_data
from .network import build_graph, build_name_index, clean_name, normalize_name, resolve_station
from .pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig
from .report import build_route, build_summary, export_report, render_report

SEPARATORS = (";", "；")
QUIT_COMMANDS = ("quit", "exit", "q")
INPUT_FORMAT_HINT = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class QueryInputError(ValueError):
    """Raised when a query line does not follow the 'Start; End' format."""


def parse_query(text):
    """Split 'Starting Station; Ending Station' into two raw station names."""
    normalized = text.strip().replace("；", ";")
    parts = normalized.split(";")
    if len(parts) != 2:
        raise QueryInputError(INPUT_FORMAT_HINT)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise QueryInputError(INPUT_FORMAT_HINT)
    return start, end


def _non_negative_int(value):
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("must be non-negative")
    return number


def build_parser():
    """Create the argparse parser for the command-line options."""
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Beijing Subway fare calculator (shortest path + fare rules).")
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file as well as printing them")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help='preferred line(s), e.g. "Line 1" (comma-separated for several)')
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def parse_line_preference(value):
    """Split a comma-separated line preference string into a list of names."""
    if not value:
        return []
    return [clean_name(part) for part in value.split(",") if clean_name(part)]


class SubwayQueryCLI:
    """Interactive query loop supporting continuous queries."""

    def __init__(self, graph, args, config, input_func=input, output=print):
        self.graph = graph
        self.args = args
        self.config = config
        self.name_index = build_name_index(graph)
        self.input_func = input_func
        self.output = output

    def run(self):
        """Process queries until the user quits or input ends. Returns exit code."""
        self.output("Beijing Subway Fare Calculator")
        self.output("Enter 'Starting Station; Ending Station' to query (type 'quit' to exit).")
        while True:
            try:
                line = self.input_func("Query> ")
            except (EOFError, KeyboardInterrupt):
                self.output("")
                break
            text = (line or "").strip()
            if not text:
                continue
            if text.lower() in QUIT_COMMANDS:
                break
            self.process_query(text)
        return 0

    def process_query(self, text):
        """Validate one query line, compute the route and print the result.

        Returns True if a result was produced.
        """
        try:
            start_raw, end_raw = parse_query(text)
        except QueryInputError as exc:
            self.output(str(exc))
            return False

        start = resolve_station(start_raw, self.name_index)
        if start is None:
            self.output(f"Starting station '{start_raw}' does not exist, "
                        "please check the station name")
            return False
        end = resolve_station(end_raw, self.name_index)
        if end is None:
            self.output(f"Ending station '{end_raw}' does not exist, "
                        "please check the station name")
            return False
        if start == end:
            self.output("Starting station cannot be the same as the ending station")
            return False

        try:
            route = build_route(self.graph, start, end, self.config)
        except Exception as exc:  # path calculation safety net
            self.output(f"Path calculation error: {exc}")
            return False
        if route is None:
            self.output(f"No route found from '{start}' to '{end}' under the current settings")
            return False

        try:
            summary = build_summary(route)
        except Exception as exc:  # fare calculation safety net
            self.output(f"Fare calculation error: {exc}")
            return False

        try:
            report = render_report(route, summary, self.config.mode, self.args.format)
        except Exception as exc:
            self.output(f"Report generation error: {exc}")
            return False

        self.output(report.content)

        if self.args.output_file:
            try:
                export_report(report, self.args.output_file)
                self.output(f"Result saved to {self.args.output_file}")
            except OSError as exc:
                self.output(f"Could not write output file: {exc}")
        return True


def main(argv=None, input_func=input, output=print):
    """Program entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        data = load_subway_data()
    except DataError as exc:
        output(f"Error: {exc}")
        return 1

    if args.check_data:
        checker = DataIntegrityChecker()
        passed = checker.check(data)
        output(checker.report())
        return 0 if passed else 1

    try:
        graph = build_graph(data)
    except DataError as exc:
        output(f"Error: {exc}")
        return 1

    known_lines = {normalize_name(line): line for line in graph.all_lines()}
    preferred = []
    for raw in parse_line_preference(args.line_preference):
        official = known_lines.get(normalize_name(raw))
        if official is None:
            output(f"Warning: line preference '{raw}' is not a known line")
            preferred.append(raw)
        else:
            preferred.append(official)

    try:
        config = PathfindingConfig(mode=args.mode,
                                   max_transfers=args.max_transfers,
                                   preferred_lines=preferred)
    except ValueError as exc:
        output(f"Error: {exc}")
        return 1

    cli = SubwayQueryCLI(graph, args, config, input_func=input_func, output=output)
    return cli.run()


if __name__ == "__main__":
    import sys

    sys.exit(main())
