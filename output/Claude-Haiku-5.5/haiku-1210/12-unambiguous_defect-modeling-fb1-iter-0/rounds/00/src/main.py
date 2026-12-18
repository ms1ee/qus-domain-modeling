"""Command-line entry point: generate data, process it and display high-value store analytics."""

from __future__ import annotations

import argparse
import os
import sys
from typing import List, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_generator import DataGenerator  # noqa: E402
from data_processor import DataProcessor  # noqa: E402
from display import DataDisplay  # noqa: E402


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="High-value store operations analytics")
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated base sales rows")
    parser.add_argument("--seed", type=int, default=42, help="random seed for simulated data")
    parser.add_argument("--segment", type=str, default=None, help="initial segment filter")
    parser.add_argument("--start", type=str, default=None, help="initial start date YYYY-MM-DD")
    parser.add_argument("--end", type=str, default=None, help="initial end date YYYY-MM-DD")
    parser.add_argument("--no-interactive", action="store_true", help="print results and exit")
    return parser.parse_args(argv)


def run(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store transactions remain after cleansing and filtering.")
        return 0

    display = DataDisplay()
    display.load_processed_data(processed)

    if args.segment:
        display.filter_by_segment(args.segment)
    if args.start or args.end:
        try:
            display.filter_by_date_range(args.start, args.end)
        except ValueError as exc:
            print(f"Error: {exc}")
            return 1

    display.show()
    display.show_segment_statistics()

    if not args.no_interactive:
        display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(run())
