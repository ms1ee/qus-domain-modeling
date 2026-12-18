"""Command-line entry point for the high-value store operations analytics tool."""

import argparse
import os
import sys

# Make sibling modules importable both as `python src/main.py` and `python -m src.main`.
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from data_generator import DataGenerator  # noqa: E402
from data_processor import DataProcessor  # noqa: E402
from display import DataDisplay  # noqa: E402


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--segment", type=str, default=None, help="initial RFM segment filter")
    parser.add_argument("--start", type=str, default=None, help="initial start date (YYYY-MM-DD)")
    parser.add_argument("--end", type=str, default=None, help="initial end date (YYYY-MM-DD)")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="print the filtered table and exit without the interactive prompt",
    )
    parser.add_argument("--seed", type=int, default=None, help="random seed for data generation")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store records remain after cleansing and filtering.")
        return 0

    display = DataDisplay()
    display.load_processed_data(processed)

    try:
        display.set_segment_filter(args.segment)
        display.set_date_filter(args.start, args.end)
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1

    print(
        f"Processed {processed['store_id'].nunique()} high-value stores "
        f"with {len(processed)} transactions."
    )
    print("")
    print("RFM segment summary:")
    print(display.segment_summary().to_string(index=False))
    print("")

    if args.no_interactive:
        print(f"[{display.filter_summary()}]")
        display.print_table()
        return 0

    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
