"""Command-line entry point.

Run from the project root with:
    python src/main.py --stores 10 --sales 100
"""

import argparse
import sys

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay


def build_parser():
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics."
    )
    parser.add_argument("--stores", type=int, default=10,
                        help="number of simulated stores (default: 10)")
    parser.add_argument("--sales", type=int, default=100,
                        help="number of simulated sales rows (default: 100)")
    parser.add_argument("--no-interactive", action="store_true",
                        help="only print the table, skip the interactive query")
    return parser


def run(num_stores, num_sales, interactive=True):
    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(num_stores, num_sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    display = DataDisplay()
    display.load_processed_data(result)

    if result.empty:
        print("No high-value store records remain after processing.")
    else:
        display.display_table()

    if interactive:
        display.run_interactive()
    return result


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        run(args.stores, args.sales, interactive=not args.no_interactive)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
