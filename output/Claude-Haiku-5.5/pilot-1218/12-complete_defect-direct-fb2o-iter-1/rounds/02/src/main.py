"""Command-line entry point: generate data, process it, display and query results."""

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
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales records")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="print the result table and statistics without starting the query prompt",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    print("Generating simulated data...")
    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    print("Processing data (cleansing, RFM, STL decomposition, value tags)...")
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    if result.empty:
        print("No high-value store transactions remain after processing.")
        return 0

    display = DataDisplay()
    display.load_processed_data(result)

    print()
    print("Segment statistics:")
    print(display.segment_statistics().to_string(index=False))
    print()

    if args.no_interactive:
        print(display.render())
        return 0

    display.interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
