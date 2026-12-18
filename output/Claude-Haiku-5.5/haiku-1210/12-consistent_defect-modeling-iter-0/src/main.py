"""Command-line entry point for the high-value store operations analytics tool."""

import argparse
import sys

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--stores", type=int, default=10, help="Number of simulated stores.")
    parser.add_argument("--sales", type=int, default=100, help="Number of simulated sales rows.")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for data generation.")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="Only print the full report table and exit.",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store transactions remain after processing.")
        return 1

    display = DataDisplay()
    display.load_processed_data(processed)

    print("High-Value Store Operations Report")
    print(display.render_table(display.get_report()))

    if args.no_interactive:
        return 0

    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
