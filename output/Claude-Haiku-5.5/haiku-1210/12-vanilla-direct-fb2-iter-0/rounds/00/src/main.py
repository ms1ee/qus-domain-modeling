"""Command-line entry point for the high-value store operations analytics tool."""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_generator import DataGenerator  # noqa: E402
from data_processor import DataProcessor  # noqa: E402
from display import DataDisplay  # noqa: E402


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (RFM + STL)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=42, help="random seed for simulated data")
    parser.add_argument("--segment", type=str, default=None,
                        help="filter by RFM segment, e.g. 'High-Value Customer'")
    parser.add_argument("--start", type=str, default=None, help="start date YYYY-MM-DD")
    parser.add_argument("--end", type=str, default=None, help="end date YYYY-MM-DD")
    parser.add_argument("--interactive", action="store_true",
                        help="enter interactive query mode after the table is shown")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store transactions remain after cleansing.")
        return 1

    display = DataDisplay()
    display.load_processed_data(processed)

    try:
        if args.segment:
            display.filter_by_segment(args.segment)
        if args.start or args.end:
            display.filter_by_date_range(args.start, args.end)
    except ValueError as exc:
        print(f"Error: {exc}")
        return 2

    display.display_table()
    display.display_segment_statistics()

    if args.interactive:
        display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
