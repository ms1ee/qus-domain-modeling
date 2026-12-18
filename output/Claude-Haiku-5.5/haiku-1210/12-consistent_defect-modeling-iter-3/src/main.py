"""Entry point: generate simulated data, run the pipeline and launch the CLI.

Usage (from the project root):
    python -m src.main [--stores N] [--sales N] [--no-interactive]
"""

import argparse
import sys

from src.data_generator import DataGenerator
from src.data_processor import DataProcessor
from src.display import DataDisplay


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="print the table and statistics once without starting the query prompt",
    )
    return parser.parse_args(argv)


def run(num_stores, num_sales, interactive=True):
    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(num_stores, num_sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    display = DataDisplay()
    display.load_processed_data(processed)

    print(
        f"Loaded {len(store_df)} stores, {len(sales_df)} raw sales rows; "
        f"{len(processed)} analytics rows after cleansing."
    )
    if processed.empty:
        print("No high-value store transactions survived cleansing.")
        return processed

    if interactive:
        display.run_interactive()
    else:
        print(display.render_table())
        print()
        print(display.render_statistics())
    return processed


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    run(args.stores, args.sales, interactive=not args.no_interactive)
    return 0


if __name__ == "__main__":
    sys.exit(main())
