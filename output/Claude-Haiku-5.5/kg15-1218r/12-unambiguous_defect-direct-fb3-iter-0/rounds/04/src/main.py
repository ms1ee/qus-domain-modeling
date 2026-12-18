"""Entry point: generate simulated data, run the analytics pipeline and open the query console."""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_generator import DataGenerator  # noqa: E402
from data_processor import DataProcessor  # noqa: E402
from display import DataDisplay  # noqa: E402


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics command-line tool."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=None, help="random seed for reproducibility")
    parser.add_argument("--segment", default=None, help="initial segment type filter")
    parser.add_argument("--start", default=None, help="start date filter (YYYY-MM-DD)")
    parser.add_argument("--end", default=None, help="end date filter (YYYY-MM-DD)")
    parser.add_argument("--no-interactive", action="store_true", help="print the table and exit")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    print(f"Processed {len(processed)} transaction rows across "
          f"{processed['store_id'].nunique() if not processed.empty else 0} high-value stores.")

    display = DataDisplay()
    display.load_processed_data(processed)
    try:
        if args.segment:
            display.filter_by_segment(args.segment)
        if args.start or args.end:
            display.filter_by_date_range(args.start, args.end)
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1

    display.show()
    if not args.no_interactive:
        display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
