"""Command-line entry point for the retail high-value store analytics tool."""

import argparse
import sys

try:
    from src.data_generator import DataGenerator
    from src.data_processor import DataProcessor
    from src.display import DataDisplay
except ImportError:  # running directly from inside src/
    from data_generator import DataGenerator
    from data_processor import DataProcessor
    from display import DataDisplay


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="print the table only and exit without interactive query mode",
    )
    args = parser.parse_args(argv)

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store transactions remain after cleansing and filtering.")
        return 1

    display = DataDisplay()
    display.load_processed_data(processed)
    print(f"Processed {len(processed)} transaction rows across "
          f"{processed['store_id'].nunique()} high-value stores.")
    if args.no_interactive:
        display.display_table()
        display.display_statistics()
        return 0

    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
