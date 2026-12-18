"""Command-line entry point for retail brand high-value store operations analytics."""
from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="High-value store operations analytics")
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales records")
    parser.add_argument("--seed", type=int, default=None, help="random seed for simulated data")
    parser.add_argument("--segment", type=str, default=None, help="initial segment type filter")
    parser.add_argument("--start", type=str, default=None, help="initial start date (YYYY-MM-DD)")
    parser.add_argument("--end", type=str, default=None, help="initial end date (YYYY-MM-DD)")
    parser.add_argument("--no-interactive", action="store_true", help="print the table and exit")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    if result.empty:
        print("No high-value store transactions remain after filtering and cleansing.")
        return 0

    display = DataDisplay()
    display.load_processed_data(result)

    try:
        if args.segment:
            display.filter_by_segment(args.segment)
        if args.start or args.end:
            display.filter_by_date_range(args.start, args.end)
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1

    print(display.format_table())
    print()
    print("Segment statistics:")
    print(display.format_stats())

    if not args.no_interactive:
        display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
