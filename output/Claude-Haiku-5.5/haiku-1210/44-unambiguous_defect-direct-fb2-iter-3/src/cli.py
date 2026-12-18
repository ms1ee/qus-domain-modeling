"""Command-line interface for the Beijing Subway fare calculator."""

from __future__ import annotations

import argparse
import os
import sys
from typing import Optional

from network import SubwayNetwork
from path_report import (
    StationNotFoundError,
    build_path_report,
    render_json,
    render_text,
)
from pathfinding import PathfindingConfig, PathNotFoundError

QUERY_SEPARATORS = (";", "；", ",", "，")

HELP_TEXT = """Commands:
  <Starting Station>; <Ending Station>   Query a route (separators: ; , ； ，)
  mode <shortest_distance|least_transfer|comprehensive>
  format <text|json>
  help                                   Show this help
  quit                                   Exit the program"""


class QueryFormatError(ValueError):
    """Raised when a query line cannot be parsed."""


class QueryError(Exception):
    """Raised for logical query errors such as identical stations."""


def parse_query(text: str) -> tuple[str, str]:
    """Split an input line of the form 'Starting Station; Ending Station'.

    Raises:
        QueryFormatError: If the separator or one of the station names is missing.
    """
    stripped = text.strip()
    found = [(stripped.find(sep), sep) for sep in QUERY_SEPARATORS if sep in stripped]
    if not found:
        raise QueryFormatError(
            "Input format incorrect, please use 'Starting Station; Ending Station' format"
        )
    index, sep = min(found)
    start = stripped[:index].strip()
    end = stripped[index + len(sep):].strip()
    if not start or not end or any(s in end for s in QUERY_SEPARATORS):
        raise QueryFormatError(
            "Input format incorrect, please use 'Starting Station; Ending Station' format"
        )
    return start, end


def match_line(network: SubwayNetwork, text: str) -> Optional[str]:
    """Return the official line name matching ``text``, or None."""
    key = network.normalize(text)
    for line in network.line_names():
        if network.normalize(line) == key:
            return line
    return None


def format_integrity_report(report: dict) -> str:
    """Render the output of ``SubwayNetwork.check_integrity``."""
    out = ["Data integrity check", "-" * 40]
    for key, value in report["stats"].items():
        out.append(f"{key}: {value}")
    out.append("")
    if report["errors"]:
        out.append(f"Errors ({len(report['errors'])}):")
        out.extend(f"  - {msg}" for msg in report["errors"])
    if report["warnings"]:
        out.append(f"Warnings ({len(report['warnings'])}):")
        out.extend(f"  - {msg}" for msg in report["warnings"])
    if not report["errors"] and not report["warnings"]:
        out.append("No problems found.")
    out.append("")
    out.append("Result: PASSED" if report["ok"] else "Result: FAILED")
    return "\n".join(out)


class QuerySession:
    """Interactive session supporting multiple sequential queries."""

    def __init__(
        self,
        network: SubwayNetwork,
        config: PathfindingConfig,
        output_format: str = "text",
        output_file: Optional[str] = None,
    ) -> None:
        self.network = network
        self.config = config
        self.output_format = output_format
        self.output_file = output_file
        self._file_written = False

    def _write_output(self, content: str) -> None:
        """Write a result to the output file (overwrite on first write, then append)."""
        if not self.output_file:
            return
        directory = os.path.dirname(os.path.abspath(self.output_file))
        os.makedirs(directory, exist_ok=True)
        mode = "a" if self._file_written else "w"
        with open(self.output_file, mode, encoding="utf-8") as handle:
            handle.write(content + "\n")
        self._file_written = True

    def run_query(self, text: str) -> None:
        """Process one 'start; end' query and print/export the result."""
        start_raw, end_raw = parse_query(text)
        if self.network.standardize(start_raw) is None:
            raise StationNotFoundError(
                f"Starting station '{start_raw}' does not exist, please check the station name"
            )
        if self.network.standardize(end_raw) is None:
            raise StationNotFoundError(
                f"Ending station '{end_raw}' does not exist, please check the station name"
            )
        if self.network.standardize(start_raw) == self.network.standardize(end_raw):
            raise QueryError("Starting station cannot be the same as the ending station")

        report = build_path_report(self.network, start_raw, end_raw, self.config)
        rendered = render_json(report) if self.output_format == "json" else render_text(report)
        print(rendered)
        self._write_output(rendered)

    def handle_line(self, text: str) -> bool:
        """Handle one line of user input. Returns False when the session should end."""
        lowered = text.lower()
        if lowered in ("quit", "exit", "q"):
            return False
        if lowered == "help":
            print(HELP_TEXT)
            return True
        if lowered.startswith("mode "):
            value = lowered[5:].strip()
            if value not in PathfindingConfig.MODES:
                print(f"Error: unknown mode '{value}'")
            else:
                self.config.mode = value
                print(f"Query mode set to {value}")
            return True
        if lowered.startswith("format "):
            value = lowered[7:].strip()
            if value not in ("text", "json"):
                print(f"Error: unknown format '{value}'")
            else:
                self.output_format = value
                print(f"Output format set to {value}")
            return True

        try:
            self.run_query(text)
        except QueryFormatError as exc:
            print(f"Error: {exc}")
        except StationNotFoundError as exc:
            print(f"Error: {exc}")
        except QueryError as exc:
            print(f"Error: {exc}")
        except PathNotFoundError as exc:
            print(f"Error: {exc}")
        except ValueError as exc:
            print(f"Error: {exc}")
        except OSError as exc:
            print(f"Error: failed to write output file: {exc}")
        except Exception as exc:  # pragma: no cover - defensive catch-all
            print(f"Error: unexpected failure during calculation: {exc}")
        return True

    def run(self) -> int:
        """Run the interactive loop until the user quits or input ends."""
        print("Beijing Subway Fare Calculator. Type 'help' for commands, 'quit' to exit.")
        while True:
            try:
                text = input("> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            text = text.strip()
            if not text:
                continue
            if not self.handle_line(text):
                break
        return 0


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (Dijkstra-based route search)."
    )
    parser.add_argument("--output_file", default=None,
                        help="Write query results to this file.")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="Output format (default: text).")
    parser.add_argument("--mode", choices=list(PathfindingConfig.MODES),
                        default="shortest_distance",
                        help="Path query mode (default: shortest_distance).")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of transfers allowed.")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line name, e.g. 'Line 1'.")
    parser.add_argument("--check_data", action="store_true",
                        help="Run the data integrity check and exit.")
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be non-negative")

    try:
        network = SubwayNetwork()
    except Exception as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = network.check_integrity()
        print(format_integrity_report(report))
        return 0 if report["ok"] else 1

    preferred: list[str] = []
    if args.line_preference:
        canonical = match_line(network, args.line_preference)
        if canonical is None:
            print(f"Warning: line '{args.line_preference}' is not in the network; "
                  "the preference will have no effect.")
            preferred = [args.line_preference.strip()]
        else:
            preferred = [canonical]

    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except ValueError as exc:
        parser.error(str(exc))
        return 2

    session = QuerySession(network, config, args.format, args.output_file)
    return session.run()
