"""Command-line entry point for the high-value store operations analytics tool.

Usage examples:
  python src/main.py
  python src/main.py --stores 10 --sales 100 --segment "High-Value Customer"
  python src/main.py --batch --start 2023-01-01 --end 2024-12-31
"""

import argparse
import sys

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay


def build_processed_data(num_stores, num_sales, seed):
    generator = DataGenerator(seed=seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(num_stores, num_sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    return processor.process_all()


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=42, help="random seed for simulation")
    parser.add_argument("--segment", type=str, default=None, help="filter by RFM segment name")
    parser.add_argument("--start", type=str, default=None, help="trans_date range start (YYYY-MM-DD)")
    parser.add_argument("--end", type=str, default=None, help="trans_date range end (YYYY-MM-DD)")
    parser.add_argument("--stats", action="store_true", help="print segment statistics")
    parser.add_argument("--batch", action="store_true", help="print results and exit without interactive mode")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    processed = build_processed_data(args.stores, args.sales, args.seed)

    display = DataDisplay()
    display.load_processed_data(processed)

    if display.data.empty:
        print("No high-value store transactions remain after extraction and cleansing.")
        return 0

    view = display.data
    if args.segment:
        view = display.filter_by_segment(args.segment)
    if args.start or args.end:
        view = display.filter_by_date_range(args.start, args.end, df=view)

    print("Processed {} transaction records.".format(len(display.data)))
    print(display.format_table(view))

    if args.stats:
        print()
        print(display.format_statistics(view))

    if not args.batch:
        print()
        display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
