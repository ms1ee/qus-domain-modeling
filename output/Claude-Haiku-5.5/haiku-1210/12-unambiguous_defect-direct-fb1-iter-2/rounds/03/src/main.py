"""Command-line entry point for the high-value store operations analytics tool."""

import argparse
import sys

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay


HELP_TEXT = """
Commands:
  show                       Show the table with current filters
  segment <name>             Filter by RFM segment type (e.g. segment High-Value Customer)
  segments                   List available segment types
  dates <start> <end>        Filter by transaction date range (YYYY-MM-DD)
  stats                      Show segment statistics (store and amount proportions)
  reset                      Clear all filters
  help                       Show this help
  quit                       Exit
"""


def run_pipeline(num_stores, num_sales):
    """Generate simulated data and run the full processing pipeline."""
    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(num_stores, num_sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()
    return processor, processed


def interactive_loop(processor, processed, display):
    segment = None
    start = None
    end = None

    def current():
        return display.filter_data(segment=segment, start_date=start, end_date=end)

    print(HELP_TEXT)
    display.show(current())

    while True:
        try:
            line = input("analytics> ").strip()
        except EOFError:
            print()
            break

        if not line:
            continue
        cmd, _, arg = line.partition(" ")
        cmd = cmd.lower()
        arg = arg.strip()

        if cmd in ("quit", "exit"):
            break
        elif cmd == "help":
            print(HELP_TEXT)
            continue
        elif cmd == "show":
            pass
        elif cmd == "reset":
            segment, start, end = None, None, None
        elif cmd == "segments":
            print("Available segments:")
            for name in display.available_segments():
                print(f"  - {name}")
            continue
        elif cmd == "segment":
            if not arg:
                print("Usage: segment <name>")
                continue
            options = display.available_segments()
            if arg not in options and arg not in DataProcessor.SEGMENT_ORDER:
                print(f"Unknown segment '{arg}'. Use 'segments' to list options.")
                continue
            segment = arg
        elif cmd == "dates":
            parts = arg.split()
            if len(parts) != 2:
                print("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                continue
            try:
                start_ts = parts[0]
                end_ts = parts[1]
                # Validate formats.
                import pandas as pd

                pd.to_datetime(start_ts)
                pd.to_datetime(end_ts)
            except (ValueError, TypeError):
                print("Invalid date format. Use YYYY-MM-DD.")
                continue
            start, end = start_ts, end_ts
        elif cmd == "stats":
            stats = processor.segment_statistics(processed)
            if stats.empty:
                print("No statistics available.")
            else:
                print(stats.to_string(index=False))
            continue
        else:
            print(f"Unknown command '{cmd}'. Type 'help' for options.")
            continue

        display.show(current())

    print("Goodbye.")


def main(argv=None):
    parser = argparse.ArgumentParser(description="High-value retail store operations analytics")
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument(
        "--no-interactive", action="store_true", help="print the table once and exit"
    )
    args = parser.parse_args(argv)

    processor, processed = run_pipeline(args.stores, args.sales)

    display = DataDisplay()
    display.load_processed_data(processed)

    if processed.empty:
        print("No high-value transactions remained after cleansing.")
        return 0

    if args.no_interactive:
        display.show()
        return 0

    interactive_loop(processor, processed, display)
    return 0


if __name__ == "__main__":
    sys.exit(main())
