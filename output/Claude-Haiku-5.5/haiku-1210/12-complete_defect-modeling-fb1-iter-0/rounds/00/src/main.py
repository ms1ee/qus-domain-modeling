"""Command-line entry point for the high-value store operations analytics tool."""

import argparse
import sys

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores (>=1)")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales records (>=0)")
    args = parser.parse_args(argv)
    if args.stores < 1:
        parser.error("--stores must be at least 1")
    if args.sales < 0:
        parser.error("--sales must be non-negative")
    return args


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store transactions remain after data cleansing.")
        return 1

    display = DataDisplay()
    display.load_processed_data(processed)
    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
