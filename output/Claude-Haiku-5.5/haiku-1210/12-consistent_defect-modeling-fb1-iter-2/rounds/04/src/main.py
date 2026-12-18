"""Command-line entry point for retail high-value store operations analytics."""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_generator import DataGenerator  # noqa: E402
from data_processor import DataProcessor  # noqa: E402
from display import DataDisplay  # noqa: E402


def build_parser():
    parser = argparse.ArgumentParser(
        description="High-value store operations analytics (simulated data)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales records")
    parser.add_argument("--no-interactive", action="store_true",
                        help="print the table and exit without the interactive prompt")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)

    print("Step 1/4: extracting simulated multi-source data...")
    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    print("Step 2/4: cleansing, integrating and computing features...")
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store records remain after filtering and cleansing.")
        return 0

    print("Step 3/4: segment statistics")
    stats = processor.segment_statistics(processed)
    print(stats.to_string(index=False))
    print()

    print("Step 4/4: transaction display")
    display = DataDisplay()
    display.load_processed_data(processed)

    if args.no_interactive:
        display.show()
        return 0

    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
