"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import re
from dataclasses import dataclass
from typing import Optional

from data_checker import DataIntegrityChecker
from data_loader import DataLoadError
from path_report import analyze_path, build_report, export_report
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig, ShortestPath
from subway_network import StationNotFoundError, SubwayError, SubwaySystem

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
SEPARATOR_PATTERN = re.compile(r"[;,，；]")
EXIT_COMMANDS = ("quit", "exit", "q")
FORMAT_CHOICES = ("text", "json")


class InputFormatError(Exception):
    """Raised when the query text does not match the expected format."""


class QueryError(Exception):
    """Raised for user-facing query problems (unknown station, same station, no route)."""


@dataclass
class QueryOptions:
    """Options that configure every query in a session."""

    mode: str = MODE_SHORTEST_DISTANCE
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None
    output_format: str = "text"
    output_file: Optional[str] = None


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculator with Dijkstra-based route planning.",
    )
    parser.add_argument("--output_file", default=None,
                        help="Append query results to this file instead of printing the report")
    parser.add_argument("--format", dest="output_format", choices=FORMAT_CHOICES, default="text",
                        help="Output format: text or json (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="Path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line name, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="Run the data integrity check and exit")
    return parser


def parse_query_text(text):
    """Split 'Starting Station; Ending Station' into its two parts.

    Accepts ';' or ',' (ASCII or full-width) as separator.

    Raises:
        InputFormatError: If the text does not contain exactly two non-empty parts.
    """
    if text is None:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    parts = [part.strip() for part in SEPARATOR_PATTERN.split(text)]
    if len(parts) != 2 or not all(parts):
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    return parts[0], parts[1]


def _resolve(system, text, role):
    """Resolve one endpoint, returning (official_name, note_or_None)."""
    try:
        official, matched = system.resolve_station(text)
    except StationNotFoundError:
        raise QueryError(f"{role} station '{text}' does not exist, please check the station name")
    note = None
    if matched:
        note = f"Note: {role.lower()} station '{text}' matched to nearest station '{official}'"
    return official, note


def resolve_endpoints(system, origin_text, destination_text):
    """Resolve both endpoints and validate them.

    Returns:
        (origin, destination, notes) where notes are informational messages.
    """
    origin, origin_note = _resolve(system, origin_text, "Starting")
    destination, destination_note = _resolve(system, destination_text, "Ending")
    if origin == destination:
        raise QueryError("Starting station cannot be the same as the ending station")
    notes = [note for note in (origin_note, destination_note) if note]
    return origin, destination, notes


def run_query(system, origin, destination, options):
    """Compute the route between two official stations and return its analysis.

    Raises:
        QueryError: If no route satisfies the constraints.
    """
    preferred = [options.line_preference] if options.line_preference else []
    config = PathfindingConfig(mode=options.mode, max_transfers=options.max_transfers,
                               preferred_lines=preferred)
    source = system.number_of(origin)
    target = system.number_of(destination)
    shortest = ShortestPath(system.graph, source, config)
    nodes, edges = shortest.path_with_edges(target)
    if not edges:
        raise QueryError(f"No route found from '{origin}' to '{destination}' under the given constraints")
    return analyze_path(system, origin, destination, options.mode, nodes, edges,
                        max_transfers=options.max_transfers,
                        line_preference=options.line_preference)


def process_query(system, text, options):
    """Handle one query line end-to-end and return the text to display.

    Raises:
        InputFormatError, QueryError, SubwayError: For user-facing problems.
    """
    origin_text, destination_text = parse_query_text(text)
    origin, destination, notes = resolve_endpoints(system, origin_text, destination_text)
    analysis = run_query(system, origin, destination, options)
    report = build_report(analysis, options.output_format)
    lines = list(notes)
    if options.output_file:
        export_report(report, options.output_file)
        lines.append(f"Report saved to {options.output_file}")
        lines.append(f"Fare: {analysis.fare_yuan} yuan")
    else:
        lines.append(report.content)
    return "\n".join(lines)


def run_session(system, options, input_func=input, output_func=print):
    """Run the continuous query loop until the user quits or input ends.

    Returns:
        Process exit code (0).
    """
    output_func("Beijing Subway Fare Calculator")
    output_func("Enter 'Starting Station; Ending Station' to query, or 'quit' to exit.")
    while True:
        try:
            text = input_func("> ")
        except EOFError:
            output_func("")
            break
        except KeyboardInterrupt:
            output_func("\nExiting.")
            break
        text = (text or "").strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break
        try:
            output_func(process_query(system, text, options))
        except InputFormatError as exc:
            output_func(f"Error: {exc}")
        except QueryError as exc:
            output_func(f"Error: {exc}")
        except SubwayError as exc:
            output_func(f"Error: {exc}")
        except OSError as exc:
            output_func(f"Error: could not write output file: {exc}")
        except Exception as exc:  # keep the session alive on unexpected failures
            output_func(f"Error: unexpected failure while processing query: {exc}")
    return 0


def main(argv=None, input_func=input, output_func=print):
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        system = SubwaySystem()
    except (DataLoadError, SubwayError, OSError) as exc:
        output_func(f"Failed to load subway data: {exc}")
        return 1

    if args.check_data:
        checker = DataIntegrityChecker(system)
        passed = checker.run()
        output_func(checker.report())
        return 0 if passed else 1

    if args.line_preference and args.line_preference not in system.all_lines():
        output_func(f"Warning: line '{args.line_preference}' is not in the network data; "
                    f"the preference will have no effect.")

    options = QueryOptions(
        mode=args.mode,
        max_transfers=args.max_transfers,
        line_preference=args.line_preference,
        output_format=args.output_format,
        output_file=args.output_file,
    )
    return run_session(system, options, input_func=input_func, output_func=output_func)
