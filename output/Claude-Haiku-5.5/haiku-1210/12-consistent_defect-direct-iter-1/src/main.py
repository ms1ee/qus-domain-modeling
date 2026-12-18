"""Command-line entry point: generate data, process it, and display results.

Usage (from the project root):
    python -m src.main [--stores N] [--sales N] [--seed S] [--no-interactive]
"""

import argparse

import pandas as pd

from src.data_generator import DataGenerator
from src.data_processor import DataProcessor
from src.display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (command line)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=42, help="random seed for simulated data")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="print the table once and exit without the interactive query prompt",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    pd.set_option("display.max_columns", None)
    pd.set_option("display.width", 250)

    print("Step 1/4: extracting simulated multi-source data...")
    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)
    print(f"  stores: {len(store_df)}, sales rows: {len(sales_df)}, warehouses: {len(warehouse_df)}")

    print("Step 2/4: integrating, cleansing and deduplicating...")
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)

    print("Step 3/4: computing RFM metrics, decomposition, tags and segments...")
    processed = processor.process_all()
    print(f"  processed rows: {len(processed)}")

    print("Step 4/4: preparing display...")
    display = DataDisplay()
    display.load_processed_data(processed)

    if args.no_interactive:
        print(display.render_table())
        return 0

    display.run_interactive()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
