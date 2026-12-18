"""Command-line entry point for the high-value store operations analytics tool."""
from __future__ import annotations

import argparse
import sys
from typing import Callable, List, Optional

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay

HELP_TEXT = """Commands:
  show                      show the current filtered table
  segments                  list RFM segment types
  segment <name>            filter by RFM segment (e.g. segment High-Value Customer)
  segment all               clear the segment filter
  dates <start> <end>       filter trans_date range (YYYY-MM-DD; use - for an open end)
  reset                     clear all filters
  stats                     show segment statistics for the current view
  help                      show this help
  quit                      exit
"""


class InteractiveSession:
    """Keeps filter state and answers interactive queries."""

    def __init__(self, display: DataDisplay) -> None:
        self.display = display
        self.segment: Optional[str] = None
        self.start: Optional[str] = None
        self.end: Optional[str] = None

    def current_view(self):
        return self.display.query(segment=self.segment, start=self.start, end=self.end)

    def describe_filters(self) -> str:
        parts = [
            f"segment={self.segment or 'all'}",
            f"start={self.start or '-'}",
            f"end={self.end or '-'}",
        ]
        return ", ".join(parts)

    def render(self, output: Callable[[str], None]) -> None:
        view = self.current_view()
        output(f"\nFilters: {self.describe_filters()}  |  rows: {len(view)}")
        output(self.display.format_table(view))

    def handle(self, line: str, output: Callable[[str], None]) -> bool:
        """Process one command line. Returns False when the session should end."""
        text = line.strip()
        if not text:
            return True
        command, _, rest = text.partition(" ")
        command = command.lower()
        rest = rest.strip()

        if command in ("quit", "exit", "q"):
            return False
        if command == "help":
            output(HELP_TEXT)
        elif command == "show":
            self.render(output)
        elif command == "segments":
            types = self.display.get_segment_types()
            output("Segment types:\n  " + "\n  ".join(types) if types else "No segments available.")
        elif command == "segment":
            if rest.lower() in ("", "all", "none", "-"):
                self.segment = None
            else:
                matches = [s for s in self.display.get_segment_types() if s.lower() == rest.lower()]
                if not matches:
                    output(f"Unknown segment '{rest}'. Use the 'segments' command to list options.")
                    return True
                self.segment = matches[0]
            self.render(output)
        elif command == "dates":
            tokens = rest.split()
            if len(tokens) != 2:
                output("Usage: dates <start> <end>   (use - for an open end)")
                return True
            start = None if tokens[0] == "-" else tokens[0]
            end = None if tokens[1] == "-" else tokens[1]
            try:
                self.display.query(start=start, end=end)
            except ValueError:
                output("Invalid date format. Use YYYY-MM-DD.")
                return True
            self.start, self.end = start, end
            self.render(output)
        elif command == "reset":
            self.segment = None
            self.start = None
            self.end = None
            self.render(output)
        elif command == "stats":
            output(self.display.format_segment_statistics(self.current_view()))
        else:
            output(f"Unknown command '{command}'. Type 'help' for the command list.")
        return True


def run_interactive(session: InteractiveSession, input_fn=input, output: Callable[[str], None] = print) -> None:
    output("Interactive mode. Type 'help' for commands.")
    session.render(output)
    while True:
        try:
            line = input_fn("query> ")
        except (EOFError, KeyboardInterrupt):
            output("")
            break
        if not session.handle(line, output):
            break


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--stores", type=int, default=50, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=3000, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=None, help="random seed for reproducibility")
    parser.add_argument("--segment", default=None, help="initial RFM segment filter")
    parser.add_argument("--start", default=None, help="initial start date (YYYY-MM-DD)")
    parser.add_argument("--end", default=None, help="initial end date (YYYY-MM-DD)")
    parser.add_argument(
        "--no-interactive", action="store_true", help="print results and exit"
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    display = DataDisplay()
    display.load_processed_data(processed)

    if processed.empty:
        print("No high-value store transactions remain after filtering and cleansing.")
        return 0

    session = InteractiveSession(display)
    try:
        display.query(segment=args.segment, start=args.start, end=args.end)
    except ValueError:
        print("Invalid date format. Use YYYY-MM-DD.")
        return 1
    session.segment = args.segment
    session.start = args.start
    session.end = args.end

    if args.no_interactive:
        session.render(print)
        print("\nSegment statistics:")
        print(display.format_segment_statistics(session.current_view()))
        return 0

    run_interactive(session)
    return 0


if __name__ == "__main__":
    sys.exit(main())
