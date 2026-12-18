"""Command-line entry point for the high-value store operations analytics tool.

Usage (from the project root):
    python -m src.main --stores 10 --sales 100
    python src/main.py --stores 10 --sales 100 --no-interactive
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_generator import DataGenerator  # noqa: E402
from data_processor import DataProcessor  # noqa: E402
from display import DataDisplay  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales records")
    parser.add_argument("--segment", type=str, default=None, help="initial RFM segment filter")
    parser.add_argument("--start", type=str, default=None, help="initial start date (YYYY-MM-DD)")
    parser.add_argument("--end", type=str, default=None, help="initial end date (YYYY-MM-DD)")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="print the filtered table and statistics, then exit",
    )
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store transactions remain after cleansing and filtering.")
        return 0

    display = DataDisplay()
    display.load_processed_data(processed)

    try:
        if args.segment or args.start or args.end:
            display.set_filters(
                segment_type=args.segment,
                start_date=args.start,
                end_date=args.end,
            )
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1

    if args.no_interactive:
        display.show()
        print()
        print("Segment statistics (all data):")
        print(display.segment_statistics().to_string(index=False))
        return 0

    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
