"""Command-line entry point: generate data, run pipeline, display results interactively."""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_generator import DataGenerator  # noqa: E402
from data_processor import DataProcessor  # noqa: E402
from display import DataDisplay  # noqa: E402


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics tool."
    )
    parser.add_argument("--stores", type=int, default=10, help="Number of simulated stores.")
    parser.add_argument(
        "--sales", type=int, default=100, help="Simulated sales transactions per store."
    )
    parser.add_argument("--seed", type=int, default=42, help="Random seed for data generation.")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="Only print the full result table and exit.",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    print("Generating simulated data...")
    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    print("Running data processing pipeline...")
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    if result.empty:
        print("No high-value store records remain after filtering and cleansing.")
        return 0

    display = DataDisplay()
    display.load_processed_data(result)

    if args.no_interactive:
        display.show()
        return 0

    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
