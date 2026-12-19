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
        description="High-value retail store operations analytics."
    )
    parser.add_argument("--stores", type=int, default=50,
                        help="number of simulated stores (default: 50)")
    parser.add_argument("--sales", type=int, default=2000,
                        help="number of simulated sales rows (default: 2000)")
    parser.add_argument("--seed", type=int, default=42,
                        help="random seed for data generation (default: 42)")
    parser.add_argument("--no-interactive", action="store_true",
                        help="print the table and exit without interactive queries")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    display = DataDisplay()
    display.load_processed_data(result)

    if result.empty:
        print("No high-value store transactions remain after cleansing.")
        return 0

    print(f"Processed {len(result)} transaction records.")
    print("\nSegment statistics:")
    print(display.render_segment_statistics())
    print()

    if args.no_interactive:
        display.print_table()
    else:
        display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
