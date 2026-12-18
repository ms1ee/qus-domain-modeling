"""Command-line entry point: generate data, process it, display results."""

import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src.data_generator import DataGenerator  # noqa: E402
from src.data_processor import DataProcessor  # noqa: E402
from src.display import DataDisplay  # noqa: E402


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (CLI)."
    )
    parser.add_argument("--stores", type=int, default=30, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=600, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=None, help="random seed for simulated data")
    parser.add_argument("--no-interactive", action="store_true",
                        help="print the table and statistics without entering the query loop")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    print("Generating simulated data...")
    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    print("Extracting, cleansing and analysing data...")
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    display = DataDisplay()
    display.load_processed_data(processed)

    if processed.empty:
        print("No high-value store records remained after filtering and cleansing.")
        return 0

    print("\n=== High-Value Store Transactions ===")
    display.print_table()

    print("\n=== RFM Segment Statistics ===")
    print(display.render_statistics())

    if not args.no_interactive:
        display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
