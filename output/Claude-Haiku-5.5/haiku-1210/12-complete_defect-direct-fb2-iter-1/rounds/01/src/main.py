"""Command-line entry point: generate data, process it, and display results."""

import argparse
import sys

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail brand store operations analytics."
    )
    parser.add_argument("--stores", type=int, default=50, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=2000, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=42, help="random seed for data generation")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="print the table once and exit instead of starting the interactive console",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    if result.empty:
        print("No high-value store records remain after integration and cleansing.")
        return 1

    display = DataDisplay()
    display.load_processed_data(result)

    print("Segmentation statistics:")
    display.show_segment_statistics()
    print()

    if args.no_interactive:
        display.show()
    else:
        display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
