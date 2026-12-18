"""Command-line entry point: generate data, process it, and display results.

Run with: python -m src.main
"""

import argparse

from src.data_generator import DataGenerator
from src.data_processor import DataProcessor
from src.display import DataDisplay


def parse_args():
    parser = argparse.ArgumentParser(description="High-value retail store operations analytics")
    parser.add_argument("--stores", type=int, default=50, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=2000, help="number of simulated sales rows")
    parser.add_argument("--no-interactive", action="store_true", help="print the table only")
    return parser.parse_args()


def main():
    args = parse_args()

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed_df = processor.process_all()

    display = DataDisplay()
    if processed_df.empty:
        print("No high-value store transactions remain after processing.")
        return
    display.load_processed_data(processed_df)
    if not args.no_interactive:
        display.interactive_query()


if __name__ == "__main__":
    main()
