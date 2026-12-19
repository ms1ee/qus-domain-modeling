"""Command-line entry point: generate data, run the pipeline, display and query results."""

import argparse
import sys

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--num-stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--num-sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=42, help="random seed for data generation")
    parser.add_argument("--segment", type=str, default=None, help="initial RFM segment filter")
    parser.add_argument("--start", type=str, default=None, help="initial start date (YYYY-MM-DD)")
    parser.add_argument("--end", type=str, default=None, help="initial end date (YYYY-MM-DD)")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="print the filtered table and statistics, then exit",
    )
    return parser.parse_args(argv)


def run_pipeline(num_stores, num_sales, seed=42):
    generator = DataGenerator(seed=seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(num_stores, num_sales)
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    return processor.process_all()


def main(argv=None):
    args = parse_args(argv)
    result = run_pipeline(args.num_stores, args.num_sales, args.seed)

    if result.empty:
        print("No high-value store records match the filtering and cleansing rules.")
        return 0

    display = DataDisplay()
    display.load_processed_data(result)
    if args.segment:
        display.set_segment_filter(args.segment)
    if args.start or args.end:
        display.set_date_range(args.start, args.end)

    if args.no_interactive:
        display.show()
        print()
        print("Segment statistics:")
        print(display.format_segment_statistics())
    else:
        display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
