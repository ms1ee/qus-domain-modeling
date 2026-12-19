"""Command-line entry point: generate simulated data, run the pipeline, display results."""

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
    parser.add_argument("--stores", type=int, default=50, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=1000, help="number of simulated sales rows")
    parser.add_argument("--segment", type=str, default=None, help="initial RFM segment filter")
    parser.add_argument("--start", type=str, default=None, help="initial start date (YYYY-MM-DD)")
    parser.add_argument("--end", type=str, default=None, help="initial end date (YYYY-MM-DD)")
    parser.add_argument(
        "--no-interactive", action="store_true", help="print the filtered table and exit"
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed is None or len(processed) == 0:
        print("No high-value transaction records remain after processing.")
        return 1

    display = DataDisplay()
    display.load_processed_data(processed)

    if args.segment or args.start or args.end:
        filtered = display.filter_data(
            segment=args.segment,
            start_date=args.start,
            end_date=args.end,
        )
        print(display.format_table(filtered))
        print()

    if args.no_interactive:
        print(display.format_statistics())
        return 0

    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
