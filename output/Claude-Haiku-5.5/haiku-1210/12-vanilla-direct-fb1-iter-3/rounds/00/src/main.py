"""Command-line entry point for the high-value store operations analytics tool."""

import argparse
import os
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from src.data_generator import DataGenerator  # noqa: E402
from src.data_processor import DataProcessor  # noqa: E402
from src.display import DataDisplay  # noqa: E402


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--stores", type=int, default=50, help="Number of simulated stores.")
    parser.add_argument("--sales", type=int, default=2000, help="Number of simulated sales rows.")
    parser.add_argument("--seed", type=int, default=None, help="Optional random seed.")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="Only print the table and statistics, without the interactive query prompt.",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if args.stores < 1 or args.sales < 1:
        print("--stores and --sales must be positive integers.")
        return 1

    print("Generating simulated multi-source data...")
    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    print("Cleansing, integrating and analyzing data...")
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    if result.empty:
        print("No high-value store records remain after cleansing and filtering.")
        return 0

    display = DataDisplay()
    display.load_processed_data(result)
    display.display_statistics()
    display.display_table()

    if not args.no_interactive:
        display.interactive_session()
    return 0


if __name__ == "__main__":
    sys.exit(main())
