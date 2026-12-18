"""
Command-line interface for the Beijing Subway fare calculation system.

Usage examples:
    python src/main.py
    python src/main.py --mode least_transfer --format json
    python src/main.py --max_transfers 2 --line_preference "Line 1" --output_file out.txt
    python src/main.py --check_data
"""

import argparse
import re

from data_loader import DataLoadError
from data_manager import DataManager
from fare_calculator import Sum_money  # noqa: F401  (re-exported for diagnostics)
from integrity import IntegrityChecker
from network import DataFormatError, StationNotFoundError, StationResolver
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig, find_path
from report import ReportGenerator, summarize_path

FORMAT_ERROR_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_COMMANDS = ("quit", "exit", "q")
_SEPARATOR_PATTERN = re.compile(r"[;,；，]")


class InputFormatError(ValueError):
    """Raised when a query string does not follow the 'Start; End' format."""


class PathQueryError(RuntimeError):
    """Raised when a route cannot be computed."""


class FareCalculationError(RuntimeError):
    """Raised when fare or summary calculation fails."""


def parse_query(text):
    """Split a query string into start and end station names.

    Accepts ';' or ',' (and their full-width forms) as separators.

    Returns:
        tuple: ``(start_raw, end_raw)``.

    Raises:
        InputFormatError: If the format is invalid.
    """
    parts = [part.strip() for part in _SEPARATOR_PATTERN.split(text.strip())]
    if len(parts) != 2 or not all(parts):
        raise InputFormatError(FORMAT_ERROR_MESSAGE)
    return parts[0], parts[1]


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Beijing Subway fare calculation system")
    parser.add_argument("--output_file", default=None,
                        help="Export query results to this file (appended per query)")
    parser.add_argument("--format", dest="fmt", choices=ReportGenerator.SUPPORTED_FORMATS,
                        default="text", help="Output format: text or json")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="Path query mode")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line(s), comma-separated, e.g. \"Line 1\"")
    parser.add_argument("--check_data", action="store_true",
                        help="Run data integrity check and exit")
    return parser.parse_args(argv)


def build_config(args, network, output):
    """Create a PathfindingConfig from CLI arguments."""
    preferences = []
    if args.line_preference:
        preferences = [item.strip() for item in args.line_preference.split(",") if item.strip()]
    for line in preferences:
        if line not in network.lines:
            output(f"Warning: preferred line '{line}' is not found in the network.")
    return PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferences,
    )


def process_query(text, network, resolver, generator, config, fmt, output):
    """Process one query string and return the generated report.

    Raises:
        InputFormatError, StationNotFoundError, ValueError: For invalid input.
        PathQueryError: If path calculation fails.
        FareCalculationError: If fare calculation fails.
    """
    start_raw, end_raw = parse_query(text)
    start, start_exact = resolver.resolve(start_raw, "Starting station")
    end, end_exact = resolver.resolve(end_raw, "Ending station")
    if not start_exact:
        output(f"Note: '{start_raw}' was matched to the nearest station '{start}'.")
    if not end_exact:
        output(f"Note: '{end_raw}' was matched to the nearest station '{end}'.")
    if start == end:
        raise ValueError("Starting station cannot be the same as the ending station")

    try:
        path = find_path(
            network.graph,
            network.number_to_name,
            network.number_of(start),
            network.number_of(end),
            config,
        )
    except ValueError:
        raise
    except Exception as exc:
        raise PathQueryError(f"Path calculation failed: {exc}") from exc
    if path is None:
        raise PathQueryError(
            f"No route found between '{start}' and '{end}' under the current settings "
            "(check --max_transfers and --line_preference)"
        )

    try:
        summary = summarize_path(path)
    except Exception as exc:
        raise FareCalculationError(f"Fare calculation failed: {exc}") from exc

    query = {
        "start": start,
        "end": end,
        "mode": config.mode,
        "max_transfers": config.max_transfers,
        "line_preference": list(config.preferred_lines),
    }
    return generator.generate(path, query, fmt, summary=summary)


def run_session(args, network, resolver, generator, config, input_func=input, output=print):
    """Run the continuous query loop until the user quits.

    Returns:
        int: Process exit code (0).
    """
    output("Enter a query as 'Starting Station; Ending Station' (or 'quit' to exit).")
    while True:
        try:
            text = input_func("Query> ")
        except (EOFError, KeyboardInterrupt):
            output("")
            break

        text = text.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break

        try:
            report = process_query(text, network, resolver, generator, config, args.fmt, output)
        except ValueError as exc:
            output(f"Error: {exc}")
            continue
        except PathQueryError as exc:
            output(f"Path error: {exc}")
            continue
        except FareCalculationError as exc:
            output(f"Fare error: {exc}")
            continue
        except Exception as exc:  # defensive: keep the session alive
            output(f"Unexpected error: {exc}")
            continue

        output(report.content)
        if args.output_file:
            try:
                generator.export(report, args.output_file, append=True)
                output(f"Result saved to {args.output_file}")
            except OSError as exc:
                output(f"Error writing output file: {exc}")
    return 0


def main(argv=None, input_func=input, output=print):
    """Entry point for the CLI.

    Returns:
        int: Process exit code.
    """
    args = parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        output("Error: --max_transfers must be a non-negative integer")
        return 2

    manager = DataManager()
    try:
        manager.load()
    except DataLoadError as exc:
        output(f"Error: {exc}")
        return 1

    if args.check_data:
        checker = IntegrityChecker(manager.get_data())
        passed = checker.run()
        output(checker.summary())
        return 0 if passed else 1

    try:
        network = manager.build_network()
    except DataFormatError as exc:
        output(f"Error: invalid dataset: {exc}")
        return 1

    resolver = StationResolver(network)
    generator = ReportGenerator()
    config = build_config(args, network, output)
    output("Beijing Subway Fare Calculator")
    return run_session(args, network, resolver, generator, config, input_func, output)
