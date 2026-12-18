"""Command-line entry point for the high-value store operations analytics tool."""

import argparse
import sys

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay

HELP_TEXT = """Commands:
  table                      show the current filtered table
  segments                   list available RFM segment types
  segment <name>             filter by segment type (e.g. segment High-Value Customer)
  dates <start> <end>        filter by transaction date range (YYYY-MM-DD)
  stats                      show segment store-count and amount proportions
  reset                      clear all filters
  help                       show this help
  quit                       exit
"""


def run_interactive(display: DataDisplay):
    print(HELP_TEXT)
    display.show()
    while True:
        try:
            line = input("\nanalytics> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if not line:
            continue
        parts = line.split()
        cmd = parts[0].lower()
        try:
            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                print(HELP_TEXT)
            elif cmd == "table":
                display.show()
            elif cmd == "segments":
                for seg in display.get_segment_types():
                    print(seg)
            elif cmd == "segment":
                name = line[len(parts[0]):].strip()
                display.set_segment_filter(name)
                display.show()
            elif cmd == "dates":
                if len(parts) != 3:
                    print("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                display.set_date_range(parts[1], parts[2])
                display.show()
            elif cmd == "stats":
                print(display.render_statistics())
            elif cmd == "reset":
                display.clear_filters()
                display.show()
            else:
                print(f"Unknown command: {cmd}. Type 'help' for options.")
        except ValueError as exc:
            print(f"Error: {exc}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="High-value retail store operations analytics")
    parser.add_argument("--stores", type=int, default=50, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=1000, help="number of simulated sales records")
    parser.add_argument("--seed", type=int, default=None, help="random seed for data generation")
    parser.add_argument("--non-interactive", action="store_true", help="print the table and exit")
    args = parser.parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    if result.empty:
        print("No high-value store transactions remained after filtering and cleansing.")
        return 1

    display = DataDisplay()
    display.load_processed_data(result)

    if args.non_interactive:
        display.show()
        return 0

    run_interactive(display)
    return 0


if __name__ == "__main__":
    sys.exit(main())
