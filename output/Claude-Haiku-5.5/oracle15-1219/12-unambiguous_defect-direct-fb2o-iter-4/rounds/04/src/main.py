"""Command-line entry point: generate data, run the pipeline, and interact."""

import argparse

import pandas as pd

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay


def parse_args():
    parser = argparse.ArgumentParser(description="High-value store operations analytics")
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=None, help="random seed for reproducibility")
    parser.add_argument("--no-interactive", action="store_true", help="only print the full table")
    return parser.parse_args()


def main():
    args = parse_args()
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", None)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    display = DataDisplay()
    display.load_processed_data(processed)

    if args.no_interactive:
        display.print_table()
    else:
        display.run_interactive()


if __name__ == "__main__":
    main()
