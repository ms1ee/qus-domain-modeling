"""Command-line entry point: generates simulated data, runs the pipeline and offers interactive queries.

Usage:
    python src/main.py [--stores 10] [--sales 100] [--seed 42] [--no-interactive]
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd  # noqa: E402

from data_generator import DataGenerator  # noqa: E402
from data_processor import DataProcessor  # noqa: E402
from display import DataDisplay  # noqa: E402


HELP_TEXT = """Commands:
  table                     show the table with the current filters
  stats                     show segment statistics (store and amount proportions)
  segments                  list available RFM segment types
  segment <name>            filter by segment type, e.g. segment High-Value Customer
  dates <start> <end>       filter by trans_date range (YYYY-MM-DD), e.g. dates 2024-01-01 2024-06-30
  reset                     clear all filters
  help                      show this help
  quit                      exit
"""


def build_processed_data(num_stores, num_sales, seed=None):
    generator = DataGenerator(seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(num_stores, num_sales)
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    return processor.process_all()


def interactive_loop(display):
    print(HELP_TEXT)
    while True:
        try:
            line = input("store-analytics> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if not line:
            continue
        parts = line.split(maxsplit=1)
        command = parts[0].lower()
        argument = parts[1].strip() if len(parts) > 1 else ""

        try:
            if command in ("quit", "exit"):
                break
            elif command == "help":
                print(HELP_TEXT)
            elif command == "table":
                print(display.render_table())
            elif command == "stats":
                print(display.render_segment_statistics())
            elif command == "segments":
                names = display.list_segments()
                print("\n".join(names) if names else "No segments available.")
            elif command == "segment":
                if not argument:
                    print("Usage: segment <name>")
                    continue
                display.filter_by_segment(argument)
                print(display.render_table())
            elif command == "dates":
                date_parts = argument.split()
                if len(date_parts) != 2:
                    print("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                display.filter_by_date_range(date_parts[0], date_parts[1])
                print(display.render_table())
            elif command == "reset":
                display.reset_filters()
                print(display.render_table())
            else:
                print(f"Unknown command: {command}. Type 'help' for the command list.")
        except (ValueError, TypeError) as exc:
            print(f"Error: {exc}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="High-value retail store operations analytics")
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=None, help="random seed for reproducible data")
    parser.add_argument("--no-interactive", action="store_true", help="print results and exit")
    args = parser.parse_args(argv)

    processed = build_processed_data(args.stores, args.sales, args.seed)

    display = DataDisplay()
    display.load_processed_data(processed)

    if processed.empty:
        print("No high-value store transactions remain after cleansing and filtering.")
        return 0

    print(f"Loaded {len(processed)} transactions across {processed['store_id'].nunique()} high-value stores.\n")
    print("Segment statistics:")
    print(display.render_segment_statistics())
    print()
    print("Transactions:")
    print(display.render_table())
    print()

    if not args.no_interactive:
        interactive_loop(display)
    return 0


if __name__ == "__main__":
    sys.exit(main())
