"""Entry point: generates simulated data, runs the analytics pipeline and starts the CLI."""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_generator import DataGenerator  # noqa: E402
from data_processor import DataProcessor  # noqa: E402
from display import DataDisplay  # noqa: E402


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics command-line tool."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=None, help="random seed for reproducibility")
    parser.add_argument("--batch", action="store_true",
                        help="print the table once and exit without interactive mode")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    # 1. Multi-source extraction
    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    # 2. Cleansing, feature engineering and segmentation
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    # 3. Display and interaction
    display = DataDisplay()
    display.load_processed_data(processed)

    if processed.empty:
        print("No high-value transactions remain after cleansing.")
        return 0

    if args.batch:
        display.print_table()
    else:
        display.interactive_session()
    return 0


if __name__ == "__main__":
    sys.exit(main())
