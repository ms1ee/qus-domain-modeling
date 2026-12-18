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
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument(
        "--non-interactive",
        action="store_true",
        help="print the results and exit without the interactive query",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    if result.empty:
        print("No high-value store transactions remain after cleansing.")
        return 0

    display = DataDisplay()
    display.load_processed_data(result)

    print("High-Value Store Operations Report")
    print(display.render_table())
    print("\nRFM Segment Statistics")
    print(display.render_segment_statistics())

    if not args.non_interactive:
        display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
