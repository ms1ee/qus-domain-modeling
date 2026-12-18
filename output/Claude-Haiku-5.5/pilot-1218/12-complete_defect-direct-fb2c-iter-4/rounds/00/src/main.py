"""Command-line entry point for the high-value store operations analytics tool."""
import argparse
import sys

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay


def run(num_stores, num_sales, interactive=True):
    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(num_stores, num_sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value transactions remain after cleansing.")
        return 1

    display = DataDisplay()
    display.load_processed_data(processed)
    if interactive:
        display.run_interactive()
    else:
        display.show_table()
        display.show_segment_statistics()
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="High-value retail store operations analytics")
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--non-interactive", action="store_true", help="print results and exit")
    args = parser.parse_args(argv)
    return run(args.stores, args.sales, interactive=not args.non_interactive)


if __name__ == "__main__":
    sys.exit(main())
