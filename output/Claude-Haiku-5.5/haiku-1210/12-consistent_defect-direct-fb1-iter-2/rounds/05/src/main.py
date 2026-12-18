"""Command-line entry point.

Usage (from the project root):
    python -m src.main --stores 20 --sales 500
    python -m src.main --segment "High-Value Customer" --no-interactive
"""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from src.data_generator import DataGenerator
from src.data_processor import DataProcessor
from src.display import DataDisplay


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--stores", type=int, default=20, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=500, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=42, help="random seed for simulated data")
    parser.add_argument("--segment", default=None, help="initial segment filter")
    parser.add_argument("--start", default=None, help="initial start date (YYYY-MM-DD)")
    parser.add_argument("--end", default=None, help="initial end date (YYYY-MM-DD)")
    parser.add_argument(
        "--no-interactive", action="store_true", help="print the table once and exit"
    )
    return parser.parse_args(argv)


def run_pipeline(stores: int, sales: int, seed: int = 42):
    generator = DataGenerator(seed=seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(stores, sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    return processor.process_all()


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    result = run_pipeline(args.stores, args.sales, args.seed)

    if result.empty:
        print("No high-value store transactions remain after processing.")
        return 0

    display = DataDisplay()
    # load_processed_data prints the filter status and the table.
    display.load_processed_data(result)

    if args.segment:
        display.filter_by_segment(args.segment)
    if args.start or args.end:
        display.filter_by_date_range(args.start, args.end)
    if args.segment or args.start or args.end:
        print()
        print(display._status_line())
        print(display.render_table())

    print()
    print("=== Segment statistics (all high-value stores) ===")
    print(display.render_statistics())

    if not args.no_interactive:
        print()
        display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
