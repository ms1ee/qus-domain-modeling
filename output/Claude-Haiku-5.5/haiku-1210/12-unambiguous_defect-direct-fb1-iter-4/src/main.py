"""Entry point: generate simulated data, run the analytics pipeline and display results."""

import argparse
import sys

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay


def build_parser():
    parser = argparse.ArgumentParser(
        description="High-value retail brand store operations analytics tool."
    )
    parser.add_argument("--stores", type=int, default=50, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=1000, help="number of simulated sales records")
    parser.add_argument("--seed", type=int, default=42, help="random seed for data generation")
    parser.add_argument(
        "--no-interactive", action="store_true", help="only print the table, skip interactive query"
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    if result.empty:
        print("No high-value store transactions available after cleansing.")
        return 0

    display = DataDisplay(interactive=not args.no_interactive)
    display.load_processed_data(result)
    if not args.no_interactive:
        display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
