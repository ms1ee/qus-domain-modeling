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
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=None, help="random seed for reproducibility")
    parser.add_argument(
        "--no-interactive", action="store_true", help="only print the result table and statistics"
    )
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    display = DataDisplay()
    if processed.empty:
        print("No high-value store records remain after extraction and cleansing.")
    else:
        display.load_processed_data(processed)
        stats = DataProcessor.segment_statistics(processed)
        print("\nRFM segment statistics:")
        view = stats.copy()
        view["store_count_proportion"] = (view["store_count_proportion"] * 100).round(2)
        view["amount_contribution_proportion"] = (view["amount_contribution_proportion"] * 100).round(2)
        view["transaction_amount"] = view["transaction_amount"].round(2)
        print(view.to_string(index=False))

    if not args.no_interactive and not processed.empty:
        display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
