"""Command-line entry point for the high-value retail store operations analytics tool.

Usage: python src/main.py [num_stores] [num_sales]
"""

import sys

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    num_stores = int(argv[0]) if len(argv) > 0 else 50
    num_sales = int(argv[1]) if len(argv) > 1 else 1000

    print(f"Generating simulated data: {num_stores} stores, {num_sales} sales records...")
    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(num_stores, num_sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    if result.empty:
        print("No high-value store transactions remain after processing.")
        return 1

    display = DataDisplay()
    display.load_processed_data(result)
    print(f"Processed {len(result)} transaction rows for "
          f"{result['store_id'].nunique()} high-value stores.")
    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
