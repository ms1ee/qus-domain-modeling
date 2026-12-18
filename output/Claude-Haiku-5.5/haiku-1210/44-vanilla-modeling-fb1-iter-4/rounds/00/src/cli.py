"""Command-line interface: argument parsing, input validation, continuous
query loop, output and file export, and data-check mode."""
import argparse
import difflib
import sys
from dataclasses import dataclass
from typing import Optional

from data_loader import DataError, DataManager
from models import Graph, Query
from pathfinding import PathfindingConfig, VALID_MODES, MODE_SHORTEST_DISTANCE, build_route
from report import generate_report

EXIT_COMMANDS = ("q", "quit", "exit")


class SubwayCLIError(Exception):
    """User-facing error raised while processing a query."""


@dataclass
class CLISettings:
    """Settings derived from command-line arguments."""

    output_file: Optional[str] = None
    format: str = "text"
    mode: str = MODE_SHORTEST_DISTANCE
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None
    check_data: bool = False


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (interactive CLI)."
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help='preferred line, e.g. "Line 1"')
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser


def _normalize_station(name: str) -> str:
    """Normalise a station name for lenient matching."""
    compact = "".join(name.split()).lower()
    if compact.endswith("站") and len(compact) > 1:
        compact = compact[:-1]
    return compact


def _normalize_line(name: str) -> str:
    """Normalise a line name for lenient matching."""
    return "".join(name.split()).lower()


def parse_query_text(text: str) -> tuple[str, str]:
    """Split 'Starting Station; Ending Station' into its two parts."""
    stripped = text.strip()
    if ";" in stripped:
        separator = ";"
    elif "；" in stripped:
        separator = "；"
    else:
        raise SubwayCLIError(
            "Input format incorrect, please use 'Starting Station; Ending Station' format"
        )
    pieces = stripped.split(separator)
    if len(pieces) != 2 or not pieces[0].strip() or not pieces[1].strip():
        raise SubwayCLIError(
            "Input format incorrect, please use 'Starting Station; Ending Station' format"
        )
    return pieces[0].strip(), pieces[1].strip()


def resolve_station(raw: str, graph: Graph, role: str) -> str:
    """Validate and standardise a station name against the official station list.

    ``role`` is 'Starting' or 'Ending' and is used in error messages.
    """
    name = raw.strip()
    if name in graph.station_to_number:
        return name
    index: dict[str, str] = {}
    for station in graph.station_to_number:
        index.setdefault(_normalize_station(station), station)
    key = _normalize_station(name)
    if key in index:
        return index[key]
    suggestions = difflib.get_close_matches(name, list(graph.station_to_number), n=3, cutoff=0.6)
    hint = f" Did you mean: {', '.join(suggestions)}?" if suggestions else ""
    raise SubwayCLIError(
        f"{role} station '{name}' does not exist, please check the station name.{hint}"
    )


def resolve_line(raw: str, graph: Graph) -> Optional[str]:
    """Return the canonical line name matching ``raw`` (case/space-insensitive), or None."""
    key = _normalize_line(raw)
    for line in graph.all_lines():
        if _normalize_line(line) == key:
            return line
    return None


def process_query(text: str, graph: Graph, settings: CLISettings) -> str:
    """Process one 'Start; End' query and return the rendered report text."""
    start_raw, end_raw = parse_query_text(text)
    start = resolve_station(start_raw, graph, "Starting")
    end = resolve_station(end_raw, graph, "Ending")
    if start == end:
        raise SubwayCLIError("Starting station cannot be the same as the ending station")

    preferred = [settings.line_preference] if settings.line_preference else []
    config = PathfindingConfig(mode=settings.mode, max_transfers=settings.max_transfers,
                               preferred_lines=preferred)
    route = build_route(graph, graph.number_of(start), graph.number_of(end), config)
    if route is None:
        raise SubwayCLIError(
            f"No route found from '{start}' to '{end}' within the configured constraints"
        )
    query = Query(
        start_station=start,
        end_station=end,
        mode=settings.mode,
        max_transfers=settings.max_transfers,
        line_preference=settings.line_preference,
    )
    return generate_report(query, route, settings.format).content


def _append_to_file(path: str, content: str) -> None:
    """Append a report to the output file."""
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(content + "\n")


def run_interactive(graph: Graph, settings: CLISettings, input_func=input) -> int:
    """Run the continuous query loop until the user quits or input ends."""
    print("Beijing Subway Fare Calculator")
    print("Enter 'Starting Station; Ending Station' (type 'quit' to exit).")
    while True:
        try:
            raw = input_func("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break
        try:
            report_text = process_query(text, graph, settings)
        except SubwayCLIError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: keep the session alive
            print(f"Error: unexpected failure while processing query: {exc}")
            continue
        print(report_text)
        if settings.output_file:
            try:
                _append_to_file(settings.output_file, report_text)
            except OSError as exc:
                print(f"Error: could not write output file '{settings.output_file}': {exc}")
    print("Goodbye.")
    return 0


def main(argv: Optional[list[str]] = None, input_func=input) -> int:
    """CLI entry point. Returns a process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    manager = DataManager()
    try:
        manager.load()
    except (OSError, ValueError, DataError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        problems = manager.check_integrity()
        if problems:
            print("Data integrity check FAILED:")
            for problem in problems:
                print(f" - {problem}")
            return 1
        print("Data integrity check PASSED.")
        return 0

    try:
        graph = manager.build_graph()
    except DataError as exc:
        print(f"Error: invalid subway data: {exc}", file=sys.stderr)
        return 1

    line_preference = None
    if args.line_preference:
        line_preference = resolve_line(args.line_preference, graph)
        if line_preference is None:
            print(f"Error: unknown line preference '{args.line_preference}'", file=sys.stderr)
            return 2

    settings = CLISettings(
        output_file=args.output_file,
        format=args.format,
        mode=args.mode,
        max_transfers=args.max_transfers,
        line_preference=line_preference,
        check_data=args.check_data,
    )
    return run_interactive(graph, settings, input_func)
