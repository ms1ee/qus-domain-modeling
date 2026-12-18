"""Command-line entry point: generate simulated data, process it, and display results."""

import argparse
import sys

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--segment", type=str, default=None,
                        help="initial RFM segment filter, e.g. 'High-Value Customer'")
    parser.add_argument("--start", type=str, default=None, help="start date YYYY-MM-DD")
    parser.add_argument("--end", type=str, default=None, help="end date YYYY-MM-DD")
    parser.add_argument("--no-interactive", action="store_true",
                        help="print the table and exit without the query prompt")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    print("Generating simulated data...")
    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    print("Processing data (integration, cleansing, RFM, STL, segmentation)...")
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store transactions remain after filtering and cleansing.")
        return 1

    display = DataDisplay()
    display.load_processed_data(processed)

    if args.segment:
        display.segment_filter = args.segment
    if args.start and args.end:
        display.start_date = args.start
        display.end_date = args.end

    if args.no_interactive:
        display.show()
        return 0

    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
