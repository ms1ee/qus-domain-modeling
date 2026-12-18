"""Command-line entry point for the high-value store operations analytics tool.

Usage (from project root):
    python src/main.py [--stores N] [--sales M] [--segment NAME]
                       [--start YYYY-MM-DD] [--end YYYY-MM-DD] [--no-interactive]
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_generator import DataGenerator  # noqa: E402
from data_processor import DataProcessor  # noqa: E402
from display import DataDisplay  # noqa: E402


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (RFM + STL)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales records")
    parser.add_argument("--segment", default=None, help="initial RFM segment filter")
    parser.add_argument("--start", default=None, help="start date filter (YYYY-MM-DD)")
    parser.add_argument("--end", default=None, help="end date filter (YYYY-MM-DD)")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="print results once and exit instead of starting the interactive prompt",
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

    if display.get_data().empty:
        print("No high-value store records remain after processing.")
        return 0

    if args.no_interactive:
        view = display.get_data()
        if args.segment:
            view = display.filter_by_segment(args.segment, df=view)
        if args.start or args.end:
            view = display.filter_by_date_range(args.start, args.end, df=view)
        print(f"Records: {len(view)}")
        print(display.render(view))
        print()
        print("Segment statistics:")
        print(display.render_statistics(display.get_data()))
        return 0

    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
