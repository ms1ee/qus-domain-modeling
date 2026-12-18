"""Command-line entry point: runs the end-to-end pipeline and an interactive query menu."""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd  # noqa: E402

from data_generator import DataGenerator  # noqa: E402
from data_processor import DataProcessor  # noqa: E402
from display import DataDisplay  # noqa: E402

MENU = """
========== High-Value Store Operations ==========
1) Show full table
2) Filter by RFM segment type
3) Filter by date range (YYYY-MM-DD)
4) Segment statistics
5) Exit
=================================================
"""


def build_processed_data(num_stores, num_sales, seed=None):
    """Generate simulated data, load it and run the full processing pipeline."""
    generator = DataGenerator(seed=seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(num_stores, num_sales)
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    return processor.process_all()


def _read_optional_date(prompt):
    text = input(prompt).strip()
    if not text:
        return None, True
    parsed = pd.to_datetime(text, errors="coerce")
    if pd.isna(parsed):
        return None, False
    return parsed, True


def interactive_loop(display):
    while True:
        print(MENU)
        try:
            choice = input("Select option: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if choice == "1":
            display.show()
        elif choice == "2":
            segments = (
                sorted(display.processed_df["segment"].dropna().unique())
                if len(display.processed_df)
                else []
            )
            print("Available segments:")
            for seg in segments:
                print(f"  - {seg}")
            segment = input("Segment name: ").strip()
            filtered = display.filter_by_segment(segment)
            print(f"Matched {len(filtered)} record(s).")
            display.show(filtered)
        elif choice == "3":
            start, ok_start = _read_optional_date("Start date (blank for none): ")
            end, ok_end = _read_optional_date("End date (blank for none): ")
            if not ok_start or not ok_end:
                print("Invalid date format. Please use YYYY-MM-DD.")
                continue
            filtered = display.filter_by_date_range(start, end)
            print(f"Matched {len(filtered)} record(s).")
            display.show(filtered)
        elif choice == "4":
            stats = display.segment_statistics()
            if len(stats) == 0:
                print("No records available.")
            else:
                print(stats.to_string(index=False))
        elif choice == "5":
            break
        else:
            print("Unknown option, please try again.")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=None, help="random seed for reproducibility")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    processed = build_processed_data(args.stores, args.sales, args.seed)

    if len(processed) == 0:
        print("No high-value store records remain after processing.")
        return

    display = DataDisplay()
    display.load_processed_data(processed)
    print(f"Loaded {len(display.processed_df)} transaction record(s).")
    display.show()
    interactive_loop(display)


if __name__ == "__main__":
    main()
