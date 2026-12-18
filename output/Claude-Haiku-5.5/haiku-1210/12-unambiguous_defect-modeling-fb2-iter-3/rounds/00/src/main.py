"""Command-line entry point: generate data, process, display and query."""

from __future__ import annotations

import argparse
import os
import sys
from typing import List, Optional

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from data_generator import DataGenerator  # noqa: E402
from data_processor import DataProcessor  # noqa: E402
from display import DataDisplay  # noqa: E402


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales records")
    parser.add_argument("--seed", type=int, default=None, help="random seed for reproducibility")
    parser.add_argument("--segment", default=None, help="initial segment filter")
    parser.add_argument("--start", default=None, help="initial start date (YYYY-MM-DD)")
    parser.add_argument("--end", default=None, help="initial end date (YYYY-MM-DD)")
    parser.add_argument(
        "--no-interactive", action="store_true", help="print the table and exit"
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    display = DataDisplay()
    display.load_processed_data(result)

    if result.empty:
        print("No high-value store transactions remain after processing.")
        return 0

    print("=== Segment statistics ===")
    display.show_segment_statistics()
    print()

    try:
        display.set_segment_filter(args.segment)
        display.set_date_filter(args.start, args.end)
    except ValueError as exc:
        print(f"Invalid initial filter: {exc}")
        return 1

    if args.no_interactive:
        print(display.render_table(display.current_view()))
        return 0

    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
