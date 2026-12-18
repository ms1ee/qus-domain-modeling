"""Command-line entry point for the retail high-value store operations analytics tool."""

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
    parser.add_argument("--stores", type=int, default=50, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=5000, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=42, help="random seed for data generation")
    parser.add_argument("--no-interactive", action="store_true",
                        help="print the table and exit without the interactive query prompt")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    print("Generating simulated data...")
    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    print("Loading, cleansing and analysing data...")
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    if result.empty:
        print("No high-value store records remain after processing.")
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
