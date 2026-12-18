"""Command-line entry point for the high-value store operations analytics tool.

Run from the project root with:
    python src/main.py [--stores N] [--sales N] [--seed S] [--no-interactive]
"""

import argparse
import os
import sys


SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data_generator import DataGenerator  # noqa: E402
from data_processor import DataProcessor  # noqa: E402
from display import DataDisplay  # noqa: E402


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (CLI)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=42, help="random seed for simulation")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="print the processed table and exit without the query prompt",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    print("Generating simulated data sources...")
    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    print("Integrating, cleansing and analysing data...")
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    display = DataDisplay()
    display.load_processed_data(processed)

    if processed.empty:
        print("No high-value store transactions remain after cleansing.")
    else:
        print(f"Processed transactions: {len(processed)}")

    print("\nSegment statistics:")
    stats = display.segment_statistics()
    if stats.empty:
        print("  (no data)")
    else:
        print(stats.to_string(index=False))

    print("\nHigh-value store transactions:")
    display.display()

    if not args.no_interactive:
        display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
