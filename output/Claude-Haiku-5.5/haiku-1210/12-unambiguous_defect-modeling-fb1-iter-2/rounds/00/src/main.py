"""Command-line entry point. Run with: python -m src.main"""

from __future__ import annotations

import argparse
import sys

from src.data_generator import DataGenerator
from src.data_processor import DataProcessor
from src.display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=42, help="random seed for data generation")
    parser.add_argument("--segment", type=str, default=None,
                        help="initial filter by RFM segment type")
    parser.add_argument("--start", type=str, default=None, help="initial start date YYYY-MM-DD")
    parser.add_argument("--end", type=str, default=None, help="initial end date YYYY-MM-DD")
    parser.add_argument("--no-interactive", action="store_true",
                        help="print the table and exit without interactive queries")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store transactions remain after filtering and cleansing.")
        return 0

    display = DataDisplay()
    display.load_processed_data(processed)

    if args.segment:
        if not display.set_segment_filter(args.segment):
            return 1
    if args.start or args.end:
        start = args.start or "1900-01-01"
        end = args.end or "2999-12-31"
        if not display.set_date_range(start, end):
            return 1

    display.show_statistics()
    if args.no_interactive:
        display.show_table()
        return 0

    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
