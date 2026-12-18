"""Command-line entry point: generate simulated data, run the pipeline, display and query results.

Run with:  python src/main.py [--stores N] [--sales N] [--seed S] [--no-interactive]
"""

import argparse
import sys

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (RFM + STL + value tags)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales records")
    parser.add_argument("--seed", type=int, default=None, help="random seed for reproducible data")
    parser.add_argument("--segment", type=str, default=None, help="initial segment type filter")
    parser.add_argument("--start", type=str, default=None, help="initial start date (YYYY-MM-DD)")
    parser.add_argument("--end", type=str, default=None, help="initial end date (YYYY-MM-DD)")
    parser.add_argument(
        "--no-interactive", action="store_true", help="print the table and exit without prompting"
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value transactions remain after cleansing. Try more stores or sales.")
        return 1

    print("Segment statistics:")
    print(processor.segment_statistics(processed).to_string(index=False))
    print()

    display = DataDisplay()
    display.load_processed_data(processed)

    try:
        if args.segment:
            display.filter_by_segment(args.segment)
        if args.start or args.end:
            display.filter_by_date_range(args.start, args.end)
    except ValueError as exc:
        print(f"Invalid filter: {exc}")
        return 2

    if args.no_interactive:
        print(display.render_table())
        return 0

    display.interactive_session()
    return 0


if __name__ == "__main__":
    sys.exit(main())
