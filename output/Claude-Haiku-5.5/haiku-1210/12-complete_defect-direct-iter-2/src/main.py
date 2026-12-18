"""Entry point: generate simulated data, run the pipeline and open the interactive query."""

import argparse
import sys

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (CLI)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="only print the table and segment statistics, then exit",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    display = DataDisplay()
    display.load_processed_data(processed)

    if processed.empty:
        print("No high-value store transactions remain after cleansing.")
        return 0

    if args.no_interactive:
        display.display_table()
        print()
        display.display_segment_statistics()
        return 0

    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
