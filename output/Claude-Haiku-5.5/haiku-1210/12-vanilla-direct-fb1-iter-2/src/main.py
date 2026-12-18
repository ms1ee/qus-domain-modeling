"""Command-line entry point for the high-value retail store operations analytics tool."""

import argparse
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data_generator import DataGenerator  # noqa: E402
from data_processor import DataProcessor  # noqa: E402
from display import DataDisplay  # noqa: E402


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=42, help="random seed for data generation")
    parser.add_argument(
        "--non-interactive",
        action="store_true",
        help="print the result table and segment statistics, then exit",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    # 1. Data extraction (simulated multi-source tables)
    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    # 2. Cleansing, feature engineering and RFM segmentation
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    # 3. Visualization / interaction
    display = DataDisplay()
    display.load_processed_data(result)

    if result.empty:
        print("No high-value store records remain after cleansing and filtering.")
        return 0

    if args.non_interactive:
        display.show_table()
        print()
        display.show_segment_statistics()
        return 0

    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
