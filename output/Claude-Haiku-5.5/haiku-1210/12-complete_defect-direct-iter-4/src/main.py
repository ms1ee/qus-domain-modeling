"""Command-line entry point.

Usage:
    python src/main.py [--stores N] [--sales N] [--no-interactive]
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_generator import DataGenerator  # noqa: E402
from data_processor import DataProcessor  # noqa: E402
from display import DataDisplay  # noqa: E402


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (CLI)."
    )
    parser.add_argument("--stores", type=int, default=50,
                        help="number of simulated stores (default: 50)")
    parser.add_argument("--sales", type=int, default=1000,
                        help="number of simulated sales records (default: 1000)")
    parser.add_argument("--no-interactive", action="store_true",
                        help="print the table and exit without interactive query")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store transaction records after cleansing.")
        return 1

    display = DataDisplay()
    display.load_processed_data(processed)

    if args.no_interactive:
        display.show()
    else:
        display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
