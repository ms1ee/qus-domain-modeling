"""Command-line entry point for the high-value retail store operations analytics tool."""

import argparse
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data_generator import DataGenerator  # noqa: E402
from data_processor import DataProcessor  # noqa: E402
from display import DataDisplay  # noqa: E402


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="print the table once and exit instead of starting the interactive query",
    )
    parser.add_argument(
        "--segment",
        type=str,
        default=None,
        help="initial RFM segment filter, e.g. 'High-Value Customer'",
    )
    parser.add_argument("--start", type=str, default=None, help="initial start date YYYY-MM-DD")
    parser.add_argument("--end", type=str, default=None, help="initial end date YYYY-MM-DD")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store records remain after cleansing. Try more stores or sales.")
        return 1

    display = DataDisplay()
    display.load_processed_data(processed)

    if args.segment:
        matched = None
        for seg in DataProcessor.SEGMENT_TYPES:
            if seg.lower() == args.segment.strip().lower():
                matched = seg
        if matched is None:
            print("Unknown segment '{}', ignoring segment filter.".format(args.segment))
        else:
            display.set_segment_filter(matched)
    if args.start or args.end:
        try:
            display.set_date_range(args.start, args.end)
        except (ValueError, TypeError) as exc:
            print("Invalid date range: {}".format(exc))

    if args.no_interactive:
        print(display.render_table())
    else:
        display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
