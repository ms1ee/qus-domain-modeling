"""Command-line entry point for the high-value retail store operations analytics tool."""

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
    parser.add_argument("--seed", type=int, default=42, help="random seed for data generation")
    parser.add_argument("--segment", type=str, default=None,
                        help="filter by segment type, e.g. 'High-Value Customer'")
    parser.add_argument("--start", type=str, default=None, help="start date filter YYYY-MM-DD")
    parser.add_argument("--end", type=str, default=None, help="end date filter YYYY-MM-DD")
    parser.add_argument("--interactive", action="store_true",
                        help="enter interactive query mode after displaying the table")
    parser.add_argument("--stats", action="store_true", help="print segment statistics")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    print("Generating simulated multi-source data...")
    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    print("Running cleansing, feature engineering and segmentation...")
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store transactions remain after processing.")
        return 0

    display = DataDisplay()
    display.load_processed_data(processed)

    if args.stats:
        display.show_segment_statistics()
        print()

    display.filter_data(segment=args.segment, start_date=args.start, end_date=args.end)
    display.show_table()

    if args.interactive:
        print()
        display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
