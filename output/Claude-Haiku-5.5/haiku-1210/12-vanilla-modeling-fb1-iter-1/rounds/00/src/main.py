"""Command-line entry point for the high-value store operations analytics tool."""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd  # noqa: E402

from data_generator import DataGenerator  # noqa: E402
from data_processor import DataProcessor  # noqa: E402
from display import DataDisplay  # noqa: E402


def build_parser():
    parser = argparse.ArgumentParser(
        description="Operational analytics for high-value retail brand stores."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--segment", type=str, default=None, help="initial segment filter")
    parser.add_argument("--start", type=str, default=None, help="initial start date YYYY-MM-DD")
    parser.add_argument("--end", type=str, default=None, help="initial end date YYYY-MM-DD")
    parser.add_argument(
        "--no-interactive", action="store_true", help="print the table and exit"
    )
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value transactions remain after filtering and cleansing.")
        return 0

    stats = processor.segment_statistics(processed)
    print("Segment statistics:")
    print(stats.to_string(index=False))
    print()

    display = DataDisplay()
    display.load_processed_data(processed)
    display.set_segment_filter(args.segment)
    if args.start or args.end:
        display.set_date_filter(args.start, args.end)

    if args.no_interactive:
        print(display.render_table())
    else:
        display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
