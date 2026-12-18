"""Command-line entry point: extraction, processing, display and interactive query.

Run from the project root with:  python -m src.main --stores 10 --sales 100
"""

import argparse
import sys

import pandas as pd

from src.data_generator import DataGenerator
from src.data_processor import DataProcessor
from src.display import DataDisplay

HELP_TEXT = """Commands:
  show                          Show the table with current filters
  segment <name>                Filter by RFM segment type (e.g. High-Value Customer)
  segment all                   Clear segment filter
  dates <start> <end>           Filter by transaction date range (YYYY-MM-DD)
  dates all                     Clear date filter
  segments                      List available segment types
  stats                         Show segment store/amount proportions
  reset                         Clear all filters
  help                          Show this help
  quit                          Exit
"""


def _build_processed_data(num_stores, num_sales, seed=None):
    generator = DataGenerator(seed=seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(num_stores, num_sales)
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    return processor.process_all()


def _interactive_loop(display):
    segment = None
    start_date = None
    end_date = None
    display.show_table(segment, start_date, end_date)
    print(HELP_TEXT)

    while True:
        try:
            line = input("query> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line:
            continue

        parts = line.split()
        cmd = parts[0].lower()
        args = parts[1:]

        try:
            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                print(HELP_TEXT)
                continue
            elif cmd == "show":
                pass
            elif cmd == "segment":
                name = " ".join(args).strip()
                if not name:
                    print("Usage: segment <name>")
                    continue
                segment = None if name.lower() == "all" else name
            elif cmd == "dates":
                if len(args) == 1 and args[0].lower() == "all":
                    start_date, end_date = None, None
                elif len(args) == 2:
                    start_date = pd.to_datetime(args[0]).strftime("%Y-%m-%d")
                    end_date = pd.to_datetime(args[1]).strftime("%Y-%m-%d")
                else:
                    print("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD> | dates all")
                    continue
            elif cmd == "segments":
                types = display.get_segment_types()
                print("\n".join(types) if types else "(no segments)")
                continue
            elif cmd == "stats":
                display.show_statistics()
                continue
            elif cmd == "reset":
                segment, start_date, end_date = None, None, None
            else:
                print(f"Unknown command: {cmd}. Type 'help' for options.")
                continue
        except (ValueError, TypeError) as exc:
            print(f"Invalid input: {exc}")
            continue

        display.show_table(segment, start_date, end_date)


def main(argv=None):
    parser = argparse.ArgumentParser(description="High-value store operations analytics")
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--no-interactive", action="store_true",
                        help="print the full table and exit")
    args = parser.parse_args(argv)

    processed = _build_processed_data(args.stores, args.sales)
    if processed.empty:
        print("No high-value store transactions remain after processing.")
        return 0

    display = DataDisplay()
    display.load_processed_data(processed)

    if args.no_interactive:
        display.show_table()
        display.show_statistics()
        return 0

    _interactive_loop(display)
    return 0


if __name__ == "__main__":
    sys.exit(main())
