"""Command-line entry point: generate data, run the analytics pipeline and start the interactive query."""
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
    parser = argparse.ArgumentParser(description="High-value retail store operations analytics.")
    parser.add_argument("--stores", type=int, default=20, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=500, help="number of simulated sales records")
    parser.add_argument("--seed", type=int, default=42, help="random seed for simulated data")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="print the full table and exit without the interactive prompt",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if args.stores < 1 or args.sales < 1:
        print("Error: --stores and --sales must be positive.")
        return 1

    print("Generating simulated source data...")
    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    print("Running cleansing, feature engineering and segmentation...")
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()
    if result.empty:
        print("No high-value store transactions remain after cleansing.")
        return 0

    display = DataDisplay()
    display.load_processed_data(result)
    if args.no_interactive:
        print(display.format_table())
        print()
        print(display.format_statistics())
        return 0

    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
