"""Command-line entry point: generate data, process it, and run the interactive display."""
import sys

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    num_stores = int(args[0]) if len(args) > 0 else 10
    num_sales = int(args[1]) if len(args) > 1 else 100

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(num_stores, num_sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store transactions available after cleansing.")
        return

    display = DataDisplay()
    display.load_processed_data(processed)
    display.run_interactive()


if __name__ == "__main__":
    main()
