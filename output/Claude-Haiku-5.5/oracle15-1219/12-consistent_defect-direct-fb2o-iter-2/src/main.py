"""Command-line entry point. Run with: python -m src.main"""

import argparse
import sys

import pandas as pd

from src.data_generator import DataGenerator
from src.data_processor import DataProcessor, SEGMENT_TYPES
from src.display import DataDisplay

MENU = """
Options:
  1) Show all records
  2) Filter by RFM segment type
  3) Filter by transaction date range
  4) Show segment statistics (store and amount proportions)
  5) Reset filters
  0) Quit
"""


def _parse_date(text):
    text = text.strip()
    if not text:
        return None
    return pd.Timestamp(text)


def _choose_segment(current):
    print("Segment types:")
    for i, name in enumerate(SEGMENT_TYPES, start=1):
        print(f"  {i}) {name}")
    raw = input("Enter number or name (blank = all segments): ").strip()
    if not raw:
        return None
    if raw.isdigit():
        idx = int(raw)
        if 1 <= idx <= len(SEGMENT_TYPES):
            return SEGMENT_TYPES[idx - 1]
        print("Invalid segment number.")
        return current
    for name in SEGMENT_TYPES:
        if name.lower() == raw.lower():
            return name
    print("Unknown segment type.")
    return current


def main(argv=None):
    parser = argparse.ArgumentParser(description="High-value store operations analytics")
    parser.add_argument("--stores", type=int, default=20, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=500, help="number of simulated sales rows")
    args = parser.parse_args(argv)

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    if result.empty:
        print("No high-value store transactions remain after processing.")
        return 1

    display = DataDisplay()
    display.load_processed_data(result)

    state = {"segment": None, "start": None, "end": None}

    try:
        while True:
            view = display.apply_filters(segment=state["segment"],
                                         start=state["start"],
                                         end=state["end"])
            print()
            print("Current filters -> segment: {}, start: {}, end: {}, rows: {}".format(
                state["segment"] or "ALL",
                state["start"].strftime("%Y-%m-%d") if state["start"] is not None else "-",
                state["end"].strftime("%Y-%m-%d") if state["end"] is not None else "-",
                len(view)))
            display.print_table(view)
            print(MENU)
            choice = input("Select option: ").strip()

            if choice == "0":
                break
            elif choice == "1":
                continue
            elif choice == "2":
                state["segment"] = _choose_segment(state["segment"])
            elif choice == "3":
                try:
                    start = _parse_date(input("Start date (YYYY-MM-DD, blank = none): "))
                    end = _parse_date(input("End date (YYYY-MM-DD, blank = none): "))
                except (ValueError, TypeError):
                    print("Invalid date format.")
                    continue
                state["start"], state["end"] = start, end
            elif choice == "4":
                stats_view = display.apply_filters(segment=None,
                                                   start=state["start"],
                                                   end=state["end"])
                print()
                display.print_segment_statistics(stats_view)
                input("Press Enter to continue...")
            elif choice == "5":
                state = {"segment": None, "start": None, "end": None}
            else:
                print("Unknown option.")
    except (EOFError, KeyboardInterrupt):
        print()

    return 0


if __name__ == "__main__":
    sys.exit(main())
