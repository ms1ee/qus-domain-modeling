"""Command-line entry point: generate data, process, and browse high-value store analytics.

Run from the project root:
    python -m src.main [--stores N] [--sales N]
"""

import argparse
import sys

from src.data_generator import DataGenerator
from src.data_processor import DataProcessor
from src.display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="High-value store operations analytics CLI")
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales records")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store transactions remain after integration and cleansing.")
        return 1

    display = DataDisplay()
    display.load_processed_data(processed)
    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
