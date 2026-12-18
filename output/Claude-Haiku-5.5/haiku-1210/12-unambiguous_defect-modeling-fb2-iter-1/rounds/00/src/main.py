"""Command-line entry point. Run with: python -m src.main"""

import argparse

from src.data_generator import DataGenerator
from src.data_processor import DataProcessor
from src.display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail brand store operations analytics."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales records")
    parser.add_argument("--seed", type=int, default=None, help="random seed for reproducibility")
    parser.add_argument(
        "--no-interactive", action="store_true", help="print the table and exit"
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    print("Step 1/4: Extracting simulated data sources...")
    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    print("Step 2/4: Cleansing, integrating and computing analytics...")
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value stores with valid transactions were found.")
        return

    print("Step 3/4: Preparing display...")
    display = DataDisplay()
    display.load_processed_data(processed)

    print("Step 4/4: Results\n")
    display.show_table()
    display.show_segment_statistics()

    if not args.no_interactive:
        display.run_interactive()


if __name__ == "__main__":
    main()
