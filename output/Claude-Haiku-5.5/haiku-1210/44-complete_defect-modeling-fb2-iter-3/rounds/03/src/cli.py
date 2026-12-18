"""Command-line interface for the Beijing Subway fare calculation system."""
from __future__ import annotations

import argparse
from typing import Callable

from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from data_manager import SubwayDataManager
from integrity_checker import DataIntegrityChecker
from models import SubwayNetwork
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES
from report import FORMAT_TEXT, SUPPORTED_FORMATS, build_report, export_report
from route_service import RouteError, RouteResult, plan_route

INPUT_PROMPT = "Enter 'Starting Station; Ending Station' (type 'q' to quit): "
FORMAT_ERROR = "Input format incorrect, please use 'Starting Station; Ending Station' format"
QUIT_WORDS = ("q", "quit", "exit")


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI).")
    parser.add_argument("--output_file", default=None,
                        help="file to which query results are appended")
    parser.add_argument("--format", dest="format", default=FORMAT_TEXT,
                        choices=SUPPORTED_FORMATS,
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", default=MODE_SHORTEST_DISTANCE, choices=VALID_MODES,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line, e.g. 'Line 1' (comma-separated for several)")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser


def parse_query_line(line: str) -> tuple[str, str]:
    """Split 'Starting Station; Ending Station' into two station names.

    Raises:
        ValueError: If the input does not follow the required format.
    """
    if line.count(";") != 1:
        raise ValueError(FORMAT_ERROR)
    start, end = (part.strip() for part in line.split(";"))
    if not start or not end:
        raise ValueError(FORMAT_ERROR)
    return start, end


def process_query(network: SubwayNetwork, raw: str, args: argparse.Namespace,
                  out: Callable[[str], None] = print) -> bool:
    """Handle one query line end to end. Returns True on success."""
    try:
        start, end = parse_query_line(raw)
    except ValueError as exc:
        out(f"Error: {exc}")
        return False

    try:
        route: RouteResult = plan_route(
            network, start, end,
            mode=args.mode,
            max_transfers=args.max_transfers,
            line_preference=args.line_preference,
        )
    except RouteError as exc:
        out(f"Error: {exc}")
        return False
    except Exception as exc:  # defensive: never crash the interactive loop
        out(f"Unexpected error during path calculation: {exc}")
        return False

    try:
        content = build_report(route, args.format)
    except ValueError as exc:
        out(f"Error: {exc}")
        return False

    out(content)
    if args.output_file:
        try:
            export_report(content, args.output_file, append=True)
            out(f"Result saved to {args.output_file}")
        except OSError as exc:
            out(f"Error: could not write output file: {exc}")
            return False
    return True


def run_interactive(network: SubwayNetwork, args: argparse.Namespace,
                    input_func: Callable[[str], str] = input,
                    out: Callable[[str], None] = print) -> int:
    """Run the continuous query loop until the user quits or input ends."""
    while True:
        try:
            raw = input_func(INPUT_PROMPT)
        except (EOFError, KeyboardInterrupt):
            out("")
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in QUIT_WORDS:
            break
        process_query(network, text, args, out)
    out("Goodbye.")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Program entry point. Returns a process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be non-negative")

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except DataLoadError as exc:
        print(f"Error: {exc}")
        return 1

    manager = SubwayDataManager(data, DATA_FILE_PATH)
    network = manager.build_network()

    if args.check_data:
        checker = DataIntegrityChecker(network)
        passed = checker.run()
        print(checker.report())
        return 0 if passed else 1

    if args.line_preference:
        known = set(network.line_names())
        for part in args.line_preference.split(","):
            name = part.strip()
            if name and name not in known:
                print(f"Warning: line '{name}' is not in the dataset")

    print("Beijing Subway Fare Calculation System")
    print(f"Loaded {len(network.stations)} stations and "
          f"{network.graph.edge_count} connections.")
    return run_interactive(network, args)
