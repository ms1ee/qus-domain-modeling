"""Command-line entry point.

Run from the project root with:
    python -m src.main [--stores N] [--sales N] [--seed S] [--non-interactive]
"""

import argparse

from src.data_generator import DataGenerator
from src.data_processor import DataProcessor
from src.display import DataDisplay


def run_pipeline(num_stores=10, num_sales=100, seed=42):
    generator = DataGenerator(seed=seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(num_stores, num_sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    return processor.process_all()


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics tool.")
    parser.add_argument("--stores", type=int, default=10,
                        help="number of simulated stores (default: 10)")
    parser.add_argument("--sales", type=int, default=100,
                        help="number of simulated sales records (default: 100)")
    parser.add_argument("--seed", type=int, default=42,
                        help="random seed for the simulated data (default: 42)")
    parser.add_argument("--non-interactive", action="store_true",
                        help="print the table once and exit")
    args = parser.parse_args(argv)

    processed = run_pipeline(args.stores, args.sales, args.seed)
    if processed.empty:
        print("No high-value transactions available after cleansing.")
        return 0

    display = DataDisplay()
    display.load_processed_data(processed)
    if args.non_interactive:
        print(display.render())
    else:
        display.run_interactive()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
