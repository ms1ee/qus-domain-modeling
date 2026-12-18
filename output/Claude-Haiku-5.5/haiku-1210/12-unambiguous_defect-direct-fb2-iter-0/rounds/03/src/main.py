"""Command-line entry point: generate data, process it and open the interactive query."""

import sys

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    num_stores = int(args[0]) if len(args) > 0 else 10
    num_sales = int(args[1]) if len(args) > 1 else 100

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(num_stores, num_sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store records remain after processing.")
        return 1

    display = DataDisplay()
    display.load_processed_data(processed)
    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
