"""Command-line interface for the Beijing Subway fare calculation system.

Supports one-shot options (``--output_file``, ``--format``, ``--mode``,
``--max_transfers``, ``--line_preference``, ``--check_data``) and an interactive
loop that accepts queries of the form ``Starting Station; Ending Station``.
"""

import argparse
import re
import sys

from data_loader import DATA_FILE_PATH, load_subway_data
from data_manager import check_data_integrity, format_integrity_report
from models import InputFormatError, PathNotFoundError, QueryLogicError, StationNotFoundError, SubwayError, load_network
from path_report import export_report, format_text_report, run_query, to_json_report
from pathfinding import VALID_MODES, PathfindingConfig


# Accepted separators between the two station names (ASCII and full-width).
SEPARATOR_PATTERN = re.compile(r"[;,\uff1b\uff0c]")
EXIT_COMMANDS = {"q", "quit", "exit"}
INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI).")
    parser.add_argument("--output_file", default=None,
                        help="Write query results to this file")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="Output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default="shortest_distance",
                        help="Path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line(s), e.g. 'Line 1' or 'Line 1,Line 2'")
    parser.add_argument("--check_data", action="store_true",
                        help="Run data integrity check and exit")
    return parser.parse_args(argv)


def parse_query(text):
    """Split a query of the form 'Start; End' into two station names.

    Raises:
        InputFormatError: If the text does not contain exactly two non-empty parts.
    """
    if text is None:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    parts = [part.strip() for part in SEPARATOR_PATTERN.split(text)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    return parts[0], parts[1]


def parse_line_preference(text):
    """Parse a comma-separated list of preferred line names."""
    if not text:
        return []
    return [part.strip() for part in re.split(r"[,\uff0c]", text) if part.strip()]


def build_config(args):
    """Create a ``PathfindingConfig`` from parsed arguments.

    Raises:
        ValueError: If an argument value is invalid.
    """
    return PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=parse_line_preference(args.line_preference),
    )


def answer_query(network, text, config, output_format):
    """Process one query string and return the rendered report.

    Returns:
        str: The formatted report (text or JSON).

    Raises:
        InputFormatError, StationNotFoundError, QueryLogicError,
        PathNotFoundError, SubwayError: On validation or calculation failures.
    """
    start, end = parse_query(text)
    result = run_query(network, start, end, config)
    if output_format == "json":
        return to_json_report(result)
    return format_text_report(result)


def _write_output(content, output_file, state):
    """Write content to the output file; first write overwrites, later writes append."""
    export_report(content, output_file, append=not state["first_write"])
    state["first_write"] = False


def check_data_mode():
    """Run the data integrity check on the data file. Returns the exit status."""
    try:
        data = load_subway_data(DATA_FILE_PATH)
    except (OSError, ValueError) as exc:
        print(f"Cannot load subway data: {exc}")
        return 1
    report = check_data_integrity(data)
    print(format_integrity_report(report))
    return 1 if report["errors"] else 0


def interactive_loop(network, config, output_format, output_file):
    """Run the continuous query loop until the user quits."""
    state = {"first_write": True}
    print("Beijing Subway fare calculator. Enter 'Starting Station; Ending Station' "
          "(or 'q' to quit).")
    while True:
        try:
            raw = input("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break
        try:
            report = answer_query(network, text, config, output_format)
        except InputFormatError as exc:
            print(str(exc))
            continue
        except StationNotFoundError as exc:
            print(str(exc))
            continue
        except QueryLogicError as exc:
            print(f"Error: {exc}")
            continue
        except PathNotFoundError as exc:
            print(f"Error: {exc}")
            continue
        except SubwayError as exc:
            print(f"Error: {exc}")
            continue
        except (ValueError, TypeError, KeyError, IndexError) as exc:
            print(f"Unexpected calculation error: {exc}")
            continue

        print(report)
        if output_file:
            try:
                _write_output(report + "\n", output_file, state)
            except OSError as exc:
                print(f"Cannot write output file '{output_file}': {exc}")
    return 0


def main(argv=None):
    """Program entry point. Returns the process exit status."""
    args = parse_args(argv)

    if args.check_data:
        return check_data_mode()

    try:
        config = build_config(args)
    except ValueError as exc:
        print(f"Invalid argument: {exc}")
        return 2

    try:
        network = load_network(DATA_FILE_PATH)
    except (OSError, ValueError) as exc:
        print(f"Cannot load subway network data: {exc}")
        return 1

    if config.preferred_lines:
        known = set(network.all_lines())
        for line in config.preferred_lines:
            if line not in known:
                print(f"Warning: line preference '{line}' is not a known line")

    return interactive_loop(network, config, args.format, args.output_file)


if __name__ == "__main__":
    sys.exit(main())
