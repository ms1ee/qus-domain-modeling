"""Command-line interface: argument parsing, input validation and query loop."""
import argparse
import sys

try:
    from network import SubwayNetwork
    from pathfinding import PathfindingConfig, VALID_MODES
    from route_service import compute_route, RouteError
    from visualization import render_report, write_report_to_file
except ImportError:  # imported as part of the 'src' package
    from src.network import SubwayNetwork
    from src.pathfinding import PathfindingConfig, VALID_MODES
    from src.route_service import compute_route, RouteError
    from src.visualization import render_report, write_report_to_file

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_COMMANDS = ("q", "quit", "exit")


class InputFormatError(ValueError):
    """Raised when the query text does not match 'Starting Station; Ending Station'."""


class StationNotFoundError(ValueError):
    """Raised when a station name does not match any official station."""


def _non_negative_int(text):
    """argparse type helper for non-negative integers."""
    try:
        value = int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: '{text}'") from exc
    if value < 0:
        raise argparse.ArgumentTypeError("value must not be negative")
    return value


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI).")
    parser.add_argument("--output_file", default=None,
                        help="write the result of each query to this file (overwritten per query)")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), e.g. 'Line 1' or 'Line 1,Line 2'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser.parse_args(argv)


def parse_query(text):
    """Split 'Starting Station; Ending Station' into raw station names.

    Raises:
        InputFormatError: If the separator or the number of parts is wrong.
    """
    if ";" not in text:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    parts = text.split(";")
    if len(parts) != 2:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    return start, end


def validate_query(network, text):
    """Parse and validate a query, returning official (start, end) station names.

    Raises:
        InputFormatError: Malformed input.
        StationNotFoundError: Unknown station name.
        ValueError: Start and end stations are identical.
    """
    raw_start, raw_end = parse_query(text)
    start = network.standardize_name(raw_start)
    if start is None:
        raise StationNotFoundError(
            f"Starting station '{raw_start}' does not exist, please check the station name")
    end = network.standardize_name(raw_end)
    if end is None:
        raise StationNotFoundError(
            f"Ending station '{raw_end}' does not exist, please check the station name")
    if start == end:
        raise ValueError("Starting station cannot be the same as the ending station")
    return start, end


def build_config(args):
    """Create a validated PathfindingConfig from parsed arguments."""
    preferred = []
    if args.line_preference:
        preferred = [item.strip() for item in args.line_preference.split(",") if item.strip()]
    config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                               preferred_lines=preferred)
    config.validate()
    return config


def run_check(network):
    """Print data integrity results. Returns a process exit code."""
    issues = network.check_integrity()
    if not issues:
        print("Data integrity check passed: no issues found.")
        return 0
    print(f"Data integrity check found {len(issues)} issue(s):")
    for idx, issue in enumerate(issues, 1):
        print(f"  {idx}. {issue}")
    return 1


def handle_query(network, config, args, text):
    """Validate, compute, print and optionally export one query."""
    start, end = validate_query(network, text)
    report = compute_route(network, start, end, config)
    content = render_report(report, args.format)
    print(content)
    if args.output_file:
        saved = write_report_to_file(content, args.output_file)
        print(f"Result saved to {saved}")


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    args = parse_args(argv)

    try:
        network = SubwayNetwork()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_check(network)

    try:
        config = build_config(args)
    except ValueError as exc:
        print(f"Invalid configuration: {exc}", file=sys.stderr)
        return 2

    if config.preferred_lines:
        known = set(network.all_lines())
        unknown = [line for line in config.preferred_lines if line not in known]
        for line in unknown:
            print(f"Warning: preferred line '{line}' is not found in the network data")

    print("Beijing Subway Fare Calculator. Enter 'Starting Station; Ending Station'.")
    print("Type 'q' to quit.")

    while True:
        try:
            text = input("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = text.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break
        try:
            handle_query(network, config, args, text)
        except (InputFormatError, StationNotFoundError) as exc:
            print(f"Error: {exc}")
        except RouteError as exc:
            print(f"Calculation error: {exc}")
        except ValueError as exc:
            print(f"Error: {exc}")
        except OSError as exc:
            print(f"Failed to write output file: {exc}")
        except Exception as exc:  # keep the session alive on unexpected failures
            print(f"Unexpected error: {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
