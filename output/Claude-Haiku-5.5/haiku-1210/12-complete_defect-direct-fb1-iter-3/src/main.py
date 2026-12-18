"""Command-line entry point for the high-value store operations analytics tool."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_generator import DataGenerator  # noqa: E402
from data_processor import DataProcessor  # noqa: E402
from display import DataDisplay  # noqa: E402


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    num_stores = int(argv[0]) if len(argv) > 0 else 50
    num_sales = int(argv[1]) if len(argv) > 1 else 2000

    print(f"Generating simulated data: {num_stores} stores, {num_sales} sales records ...")
    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(num_stores, num_sales)

    print("Cleansing, integrating and analysing data ...")
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    display = DataDisplay()
    display.load_processed_data(processed)
    display.run_interactive()


if __name__ == "__main__":
    main()
