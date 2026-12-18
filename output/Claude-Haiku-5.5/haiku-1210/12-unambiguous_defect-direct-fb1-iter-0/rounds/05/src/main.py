"""Command-line entry point: generate data, process, and display/query results.

Run from the project root with:  python -m src.main
"""

import argparse
import sys

from src.data_generator import DataGenerator
from src.data_processor import DataProcessor
from src.display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="High-value store operations analytics.")
    parser.add_argument("--stores", type=int, default=10, help="Number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="Number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for data generation")
    parser.add_argument("--no-interactive", action="store_true",
                        help="Only print the table without interactive query")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    if result.empty:
        print("No high-value store records remain after filtering and cleansing.")
        return 0

    print("RFM segment statistics:")
    print(processor.segment_statistics(result).to_string(index=False))
    print()

    display = DataDisplay()
    display.load_processed_data(result)
    if args.no_interactive:
        display.show()
    else:
        display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
