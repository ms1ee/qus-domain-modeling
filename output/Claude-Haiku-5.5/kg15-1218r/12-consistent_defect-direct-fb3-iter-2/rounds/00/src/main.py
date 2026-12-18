"""Command-line entry point for retail high-value store operations analytics."""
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
    parser = argparse.ArgumentParser(description="High-value store operations analytics CLI")
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores (default: 10)")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows (default: 100)")
    parser.add_argument("--seed", type=int, default=None, help="random seed for reproducible simulation")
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
        print("No high-value store records remain after filtering and cleansing.")
        return 0

    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
