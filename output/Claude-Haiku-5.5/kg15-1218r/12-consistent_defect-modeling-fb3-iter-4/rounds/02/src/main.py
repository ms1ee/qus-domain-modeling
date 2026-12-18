"""Command-line entry point for the high-value store operations analytics tool."""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_generator import DataGenerator  # noqa: E402
from data_processor import DataProcessor, SEGMENT_ORDER  # noqa: E402
from display import DataDisplay  # noqa: E402


MENU = """
==== High-Value Store Analytics ====
1) Show full table
2) Filter by RFM segment
3) Filter by date range (YYYY-MM-DD)
4) Segment statistics
q) Quit
"""


def run_interactive(display, processor, processed):
    while True:
        print(MENU)
        try:
            choice = input("Select option: ").strip().lower()
        except EOFError:
            print()
            break

        if choice == "1":
            display.display_table(processed)
        elif choice == "2":
            print("Available segments:")
            for seg in SEGMENT_ORDER:
                print("  - " + seg)
            segment = input("Segment name: ").strip()
            filtered = display.filter_by_segment(segment, df=processed)
            display.display_table(filtered)
        elif choice == "3":
            start = input("Start date (blank for none): ").strip() or None
            end = input("End date (blank for none): ").strip() or None
            try:
                filtered = display.filter_by_date_range(start, end, df=processed)
            except (ValueError, TypeError) as exc:
                print("Invalid date: {}".format(exc))
                continue
            display.display_table(filtered)
        elif choice == "4":
            stats = processor.segment_statistics(processed)
            print(stats.to_string(index=False))
        elif choice == "q":
            break
        else:
            print("Unknown option, please try again.")


def main(argv=None):
    parser = argparse.ArgumentParser(description="High-value retail store operations analytics")
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales records")
    parser.add_argument("--seed", type=int, default=42, help="random seed for simulated data")
    parser.add_argument(
        "--non-interactive",
        action="store_true",
        help="print the full processed table and exit",
    )
    args = parser.parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    display = DataDisplay()
    display.load_processed_data(processed)

    print("Processed {} transaction rows.".format(len(processed)))

    if args.non_interactive:
        display.display_table()
        return 0

    run_interactive(display, processor, processed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
