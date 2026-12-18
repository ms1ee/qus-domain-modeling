"""Command-line entry point.

Usage (from project root):
    python -m src.main [--stores N] [--sales N] [--seed S]
"""

import argparse
import sys

from src.data_generator import DataGenerator
from src.data_processor import DataProcessor
from src.display import DataDisplay


MENU_TEXT = """
==== High-Value Store Operations Analytics ====
  1. Show all records
  2. Filter by RFM segment
  3. Filter by date range (YYYY-MM-DD)
  4. Segment statistics
  5. Reset filters
  q. Quit
"""


def build_pipeline(num_stores, num_sales, seed=None):
    generator = DataGenerator(seed=seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(num_stores, num_sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    return processor.process_all()


def _choose_segment(display, input_func, output_func):
    segments = display.list_segments()
    if not segments:
        output_func("No segments available.")
        return None
    output_func("Available segments:")
    for idx, name in enumerate(segments, start=1):
        output_func(f"  {idx}. {name}")
    raw = input_func("Enter segment number or name: ").strip()
    if raw.isdigit() and 1 <= int(raw) <= len(segments):
        return segments[int(raw) - 1]
    return raw


def run_cli(result_df, input_func=input, output_func=print):
    display = DataDisplay()
    display.load_processed_data(result_df)

    output_func(display.render_table())
    while True:
        output_func(MENU_TEXT)
        try:
            choice = input_func("Command: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            output_func("")
            break

        if choice in ("q", "quit", "exit", "0"):
            break

        if choice == "1":
            display.reset_filters()
            output_func(display.render_table())

        elif choice == "2":
            segment = _choose_segment(display, input_func, output_func)
            if segment:
                filtered = display.filter_by_segment(segment)
                output_func(f"{len(filtered)} record(s) for segment '{segment}':")
                output_func(display.render_table())

        elif choice == "3":
            start = input_func("Start date (YYYY-MM-DD, blank = open): ").strip()
            end = input_func("End date (YYYY-MM-DD, blank = open): ").strip()
            try:
                filtered = display.filter_by_date_range(start or None, end or None)
                output_func(f"{len(filtered)} record(s) in date range:")
                output_func(display.render_table())
            except (ValueError, TypeError) as exc:
                output_func(f"Invalid date: {exc}")

        elif choice == "4":
            output_func(display.segment_statistics().to_string(index=False))

        elif choice == "5":
            display.reset_filters()
            output_func("Filters reset.")
            output_func(display.render_table())

        else:
            output_func("Unknown command.")

    output_func("Goodbye.")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="High-value store operations analytics")
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=None, help="random seed for reproducibility")
    args = parser.parse_args(argv)

    result_df = build_pipeline(args.stores, args.sales, seed=args.seed)
    if result_df.empty:
        print("No high-value transaction records remain after processing.")
        return 1

    return run_cli(result_df)


if __name__ == "__main__":
    sys.exit(main())
