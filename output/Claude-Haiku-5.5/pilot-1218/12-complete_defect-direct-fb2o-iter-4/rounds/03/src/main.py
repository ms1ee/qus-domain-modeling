"""Command-line entry point for the high-value store operations analytics tool.

Usage:
    python src/main.py [num_stores] [num_sales]
"""

import sys

import pandas as pd

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    num_stores = int(argv[0]) if len(argv) > 0 else 10
    num_sales = int(argv[1]) if len(argv) > 1 else 100

    print(f"Generating simulated data: {num_stores} stores, {num_sales} sales records...")
    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(num_stores, num_sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    if result.empty:
        print("No high-value store transactions remained after processing.")
        return 0

    stats = processor.segment_statistics(result)

    display = DataDisplay()
    display.load_processed_data(result)
    display.set_statistics(stats)

    with pd.option_context("display.max_columns", None, "display.width", 200):
        print("\nSegment statistics:")
    display.print_statistics()
    display.interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
