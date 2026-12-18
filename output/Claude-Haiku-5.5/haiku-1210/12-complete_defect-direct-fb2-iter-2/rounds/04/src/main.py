"""Command-line entry point.

Usage (from the project root):
    python -m src.main --stores 10 --sales 100 --seed 42
"""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from src.data_generator import DataGenerator
from src.data_processor import DataProcessor
from src.display import DataDisplay


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Operational analytics for high-value retail brand stores."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales records")
    parser.add_argument("--seed", type=int, default=None, help="random seed for simulated data")
    parser.add_argument("--segment", type=str, default=None, help="initial RFM segment filter")
    parser.add_argument("--start", type=str, default=None, help="initial trans_date start (YYYY-MM-DD)")
    parser.add_argument("--end", type=str, default=None, help="initial trans_date end (YYYY-MM-DD)")
    parser.add_argument(
        "--no-interactive", action="store_true", help="print the table and exit without prompting"
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No High Value store transactions remain after cleansing.")
        return 0

    display = DataDisplay()
    display.load_processed_data(processed)
    try:
        if args.segment:
            display.set_segment_filter(args.segment)
        if args.start or args.end:
            display.set_date_range(args.start, args.end)
    except ValueError as exc:
        print(f"Invalid filter: {exc}")
        return 2

    print(display.render_table())
    if args.no_interactive:
        return 0
    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
