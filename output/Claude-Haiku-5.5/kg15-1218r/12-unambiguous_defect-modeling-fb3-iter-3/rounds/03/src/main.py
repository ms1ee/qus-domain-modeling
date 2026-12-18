"""Entry point: generate simulated data, run the analytics pipeline and display results.

Usage (from the project root):
    python src/main.py --stores 10 --sales 100
    python src/main.py --stores 10 --sales 100 --segment "High-Value Customer" --start 2023-01-01 --end 2024-12-31
    python src/main.py --interactive
"""

import argparse
import sys

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay


def build_parser():
    parser = argparse.ArgumentParser(description="High-value retail store operations analytics")
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales records")
    parser.add_argument("--segment", type=str, default=None, help="filter by RFM segment type")
    parser.add_argument("--start", type=str, default=None, help="start date (YYYY-MM-DD)")
    parser.add_argument("--end", type=str, default=None, help="end date (YYYY-MM-DD)")
    parser.add_argument("--interactive", action="store_true", help="start interactive query mode")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store transactions remain after processing.")
        return 1

    display = DataDisplay()
    display.load_processed_data(processed)

    print("== Segment statistics ==")
    print(display.format_statistics())
    print()

    if args.segment:
        display.filter_by_segment(args.segment)
    if args.start or args.end:
        display.filter_by_date_range(args.start, args.end)

    print("== Store operations table ==")
    display.show_table()

    if args.interactive:
        print()
        display.run_interactive()

    return 0


if __name__ == "__main__":
    sys.exit(main())
