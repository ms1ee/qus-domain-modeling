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
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--stores", type=int, default=50, help="Number of simulated stores.")
    parser.add_argument("--sales", type=int, default=2000, help="Number of simulated sales records.")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for data generation.")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    print("Generating simulated data sources...")
    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    print("Running integration, cleansing, feature engineering and segmentation...")
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value transaction data available after cleansing.")
        return 1

    display = DataDisplay()
    display.load_processed_data(processed)
    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
