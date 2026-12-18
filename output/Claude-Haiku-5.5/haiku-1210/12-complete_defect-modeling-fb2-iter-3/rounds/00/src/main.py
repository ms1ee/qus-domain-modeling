"""Command-line entry point for the high-value store operations analytics tool."""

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
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales records")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="print the processed table and exit without interactive query",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    print("[1/4] Extracting simulated multi-source data...")
    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    print("[2/4] Cleansing, integrating and computing features...")
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    if result.empty:
        print("No high-value store transactions remained after cleansing.")
        return 0

    print(f"[3/4] Processed {len(result)} transaction rows for "
          f"{result['store_id'].nunique()} high-value stores.")

    print("[4/4] Preparing command-line display...")
    display = DataDisplay()
    display.load_processed_data(result)

    if args.no_interactive:
        print(display.render())
        return 0

    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
