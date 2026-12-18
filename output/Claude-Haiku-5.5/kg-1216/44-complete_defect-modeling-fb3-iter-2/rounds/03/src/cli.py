"""Command-line interface: argument parsing, input validation and the query loop."""
import argparse
import sys
from datetime import datetime
from typing import Callable, Optional, Tuple

from data_loader import DATA_FILE_PATH, load_subway_data
from integrity import DataIntegrityChecker
from network import SubwayNetwork
from pathfinding import (MODE_SHORTEST_DISTANCE, VALID_MODES, NoRouteError,
                         PathfindingConfig, find_route)
from reporting import build_report, make_query_info, summarize_route, write_report
from reporting import SUPPORTED_FORMATS, Report

INPUT_FORMAT_HINT = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_WORDS = ("q", "quit", "exit")


class QueryError(Exception):
    """A user-facing error raised while processing one query."""


def parse_query_text(text: str) -> Tuple[str, str]:
    """Split 'Starting Station; Ending Station' into two raw station names."""
    if text.count(";") != 1:
        raise QueryError(INPUT_FORMAT_HINT)
    start, end = (part.strip() for part in text.split(";"))
    if not start or not end:
        raise QueryError(INPUT_FORMAT_HINT)
    return start, end


def resolve_stations(network: SubwayNetwork, start_raw: str, end_raw: str) -> Tuple[str, str]:
    """Standardize station names and apply logical validation."""
    start = network.standardize_station(start_raw)
    if start is None:
        raise QueryError(f"Starting station '{start_raw}' does not exist, please check the station name")
    end = network.standardize_station(end_raw)
    if end is None:
        raise QueryError(f"Ending station '{end_raw}' does not exist, please check the station name")
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")
    return start, end


def build_config(args: argparse.Namespace) -> PathfindingConfig:
    """Create the pathfinding configuration from command-line arguments."""
    preferred = [args.line_preference] if args.line_preference else []
    return PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers, preferred_lines=preferred)


def answer_query(network: SubwayNetwork, text: str, args: argparse.Namespace) -> Report:
    """Process one 'start; end' query and return the rendered report."""
    start_raw, end_raw = parse_query_text(text)
    start, end = resolve_stations(network, start_raw, end_raw)
    config = build_config(args)
    try:
        route = find_route(network, start, end, config)
    except NoRouteError:
        raise
    except Exception as exc:  # path calculation exception handling
        raise QueryError(f"path calculation failed: {exc}") from exc
    try:
        summary = summarize_route(route)
    except Exception as exc:  # fare calculation exception handling
        raise QueryError(f"fare calculation failed: {exc}") from exc
    query = make_query_info(start, end, args.mode, args.max_transfers,
                            args.line_preference, datetime.now())
    return build_report(route, summary, query, args.format, args.output_file)


def run_session(network: SubwayNetwork, args: argparse.Namespace,
                input_func: Callable[[str], str] = input,
                output: Callable[..., None] = print) -> None:
    """Continuous query loop: keeps prompting until the user quits."""
    output("Beijing Subway fare calculator")
    output("Enter 'Starting Station; Ending Station' (type 'quit' to exit).")
    while True:
        try:
            text = input_func("> ")
        except (EOFError, KeyboardInterrupt):
            output("")
            break
        text = text.strip()
        if not text:
            continue
        if text.casefold() in EXIT_WORDS:
            break
        try:
            report = answer_query(network, text, args)
        except (QueryError, NoRouteError) as exc:
            output(f"Error: {exc}")
            continue
        except Exception as exc:  # keep the session alive on unexpected failures
            output(f"Error: unexpected failure while processing query: {exc}")
            continue

        output(report.content)
        if report.output_file:
            try:
                write_report(report)
                output(f"Results appended to {report.output_file}")
            except OSError as exc:
                output(f"Error: could not write output file: {exc}")


def build_arg_parser() -> argparse.ArgumentParser:
    """Define the command-line options."""
    parser = argparse.ArgumentParser(description="Beijing Subway fare calculation system")
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=SUPPORTED_FORMATS, default="text",
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of line transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def main(argv=None) -> int:
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except (OSError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1
    try:
        network = SubwayNetwork(data)
    except (KeyError, TypeError, ValueError) as exc:
        print(f"Error: invalid subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        result = DataIntegrityChecker().check(network)
        print(result.format())
        return 0 if result.passed else 1

    if args.line_preference:
        official = network.standardize_line(args.line_preference)
        if official is None:
            parser.error(f"unknown line '{args.line_preference}'")
        args.line_preference = official

    run_session(network, args)
    return 0
