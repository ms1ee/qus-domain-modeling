"""Command-line entry point.

Run from the project root with:
    python -m src.main --stores 10 --sales 100
"""

from __future__ import annotations

import argparse
import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.data_generator import DataGenerator  # noqa: E402
from src.data_processor import DataProcessor  # noqa: E402
from src.display import DataDisplay  # noqa: E402


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Retail brand high-value store operations analytics."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=42, help="random seed for simulated data")
    parser.add_argument("--segment", default=None, help="initial RFM segment filter")
    parser.add_argument("--start-date", default=None, help="initial start date (YYYY-MM-DD)")
    parser.add_argument("--end-date", default=None, help="initial end date (YYYY-MM-DD)")
    parser.add_argument(
        "--no-interactive", action="store_true", help="print the table and exit"
    )
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value transactions remain after cleansing.")
        return 0

    print("Segment statistics:")
    print(processor.segment_statistics(processed).to_string(index=False))
    print()

    display = DataDisplay()
    display.load_processed_data(processed)

    if args.segment:
        display.filter_by_segment(args.segment)
    if args.start_date or args.end_date:
        try:
            display.filter_by_date_range(args.start_date, args.end_date)
        except (ValueError, TypeError) as exc:
            print(f"Invalid date range: {exc}")
            return 1

    display.show()

    if not args.no_interactive:
        display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
