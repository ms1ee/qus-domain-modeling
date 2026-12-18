"""Command-line entry point for the high-value store operations analytics tool."""

import argparse
import sys

from src.data_generator import DataGenerator
from src.data_processor import DataProcessor
from src.display import DataDisplay


def build_parser():
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (RFM + STL)."
    )
    parser.add_argument("--stores", type=int, default=20, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=500, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=None, help="random seed for data generation")
    parser.add_argument("--segment", type=str, default=None, help="filter by RFM segment name")
    parser.add_argument("--start", type=str, default=None, help="start date (YYYY-MM-DD)")
    parser.add_argument("--end", type=str, default=None, help="end date (YYYY-MM-DD)")
    parser.add_argument(
        "--interactive", action="store_true", help="start the interactive query mode"
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    display = DataDisplay()
    display.load_processed_data(processed)

    if args.segment:
        display.filter_by_segment(args.segment)
    if args.start or args.end:
        try:
            display.filter_by_date_range(args.start, args.end)
        except (ValueError, TypeError):
            print("Invalid date format. Use YYYY-MM-DD.")
            return 1

    if args.interactive:
        display.run_interactive()
    else:
        print(display.format_table())
        print()
        print(display.format_statistics())
    return 0


if __name__ == "__main__":
    sys.exit(main())
