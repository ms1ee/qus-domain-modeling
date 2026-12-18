"""Command-line entry point: generate data, process it, and display results."""

import argparse
import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.data_generator import DataGenerator  # noqa: E402
from src.data_processor import DataProcessor  # noqa: E402
from src.display import DataDisplay  # noqa: E402


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (command line)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="print the table only, without starting the interactive query",
    )
    return parser.parse_args(argv)


def run(num_stores=10, num_sales=100, interactive=True):
    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(num_stores, num_sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    if result.empty:
        print("No high-value store transactions remain after filtering and cleansing.")
        return 0

    display = DataDisplay()
    display.load_processed_data(result)

    print("Segment statistics:")
    display.show_statistics()
    print()
    print("High-value store operations table:")
    display.show_table()

    if interactive:
        display.interactive_query()
    return 0


def main(argv=None):
    args = parse_args(argv)
    return run(args.stores, args.sales, interactive=not args.no_interactive)


if __name__ == "__main__":
    sys.exit(main())
