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
        description="Operational analytics for high-value retail brand stores."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=None, help="random seed for data generation")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="print the report and exit without the interactive query mode",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed_df = processor.process_all()

    if processed_df.empty:
        print("No high-value store transactions remain after cleansing and filtering.")
        return 1

    display = DataDisplay()
    display.load_processed_data(processed_df)

    print("Segment statistics:")
    print(display.segment_statistics().to_string(index=False))
    print()
    display.print_report()

    if not args.no_interactive:
        print()
        display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
