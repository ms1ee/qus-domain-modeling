"""Command-line entry point for the retail high-value store operations analytics tool."""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_generator import DataGenerator  # noqa: E402
from data_processor import DataProcessor  # noqa: E402
from display import DataDisplay  # noqa: E402


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--stores", type=int, default=50, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=1000, help="number of simulated sales rows")
    parser.add_argument("--segment", default=None, help="initial RFM segment filter")
    parser.add_argument("--start", default=None, help="initial start date (YYYY-MM-DD)")
    parser.add_argument("--end", default=None, help="initial end date (YYYY-MM-DD)")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="only print the table and exit",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    if result.empty:
        print("No high-value store transactions remain after processing.")
        return 1

    display = DataDisplay()
    display.load_processed_data(result)

    if args.segment and DataDisplay.resolve_segment(args.segment) is None:
        print(f"Unknown segment '{args.segment}'.")
        return 2

    initial_segment = DataDisplay.resolve_segment(args.segment) if args.segment else None
    view = display.filter_by_segment(display._data, initial_segment)
    view = display.filter_by_date_range(view, args.start, args.end)

    print("High-value store operations overview")
    print("Segment statistics:")
    print(display.format_statistics())
    print()
    display.show(view)

    if not args.no_interactive:
        display.run_interactive(
            segment=args.segment,
            start=args.start,
            end=args.end,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
