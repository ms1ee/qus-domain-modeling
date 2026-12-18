"""Command-line entry point for the high-value store operations analytics tool."""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_generator import DataGenerator  # noqa: E402
from data_processor import DataProcessor  # noqa: E402
from display import DataDisplay  # noqa: E402


def build_parser():
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales records")
    parser.add_argument("--seed", type=int, default=42, help="random seed for data simulation")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="print the table once and exit instead of starting the query prompt",
    )
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    if result.empty:
        print("No high-value store transactions remain after cleansing.")
        return 0

    stats = processor.segment_statistics(result).copy()
    stats["store_ratio"] = (stats["store_ratio"] * 100).round(2).astype(str) + "%"
    stats["amount_ratio"] = (stats["amount_ratio"] * 100).round(2).astype(str) + "%"
    stats["amount_total"] = stats["amount_total"].round(2)
    print("Segmentation statistics:")
    print(stats.to_string(index=False))
    print()

    display = DataDisplay()
    display.load_processed_data(result)
    if args.no_interactive:
        display.print_table()
    else:
        display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
