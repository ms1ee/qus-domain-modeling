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


def build_parser():
    parser = argparse.ArgumentParser(
        description="Operational analytics for high-value retail brand stores."
    )
    parser.add_argument("--stores", type=int, default=20, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=500, help="number of simulated sales rows")
    parser.add_argument(
        "--non-interactive",
        action="store_true",
        help="print the table once and exit without interactive queries",
    )
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.stores <= 0 or args.sales < 0:
        print("Error: --stores must be positive and --sales must be non-negative.")
        return 2

    print("Generating simulated data ...")
    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    print("Running cleansing, feature engineering and segmentation ...")
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    if result.empty:
        print("No high-value store records available after processing.")
        return 1

    display = DataDisplay()
    display.load_processed_data(result)
    if args.non_interactive:
        display.show()
    else:
        display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
