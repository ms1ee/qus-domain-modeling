"""Command-line entry point.

Run with:  python src/main.py [--stores N] [--sales N] [--no-interactive]
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_generator import DataGenerator  # noqa: E402
from data_processor import DataProcessor  # noqa: E402
from display import DataDisplay  # noqa: E402


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="High-value store operations analytics")
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales records")
    parser.add_argument("--seed", type=int, default=42, help="random seed for simulated data")
    parser.add_argument("--no-interactive", action="store_true", help="only print the table and exit")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    print("Generating simulated data...")
    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    print("Cleansing, integrating and analysing data...")
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store transactions remain after cleansing.")
        return 0

    display = DataDisplay()
    display.load_processed_data(processed)

    print("\nSegment statistics:")
    stats = display.segment_statistics()
    print(stats.to_string(index=False) if not stats.empty else "(no data)")

    if args.no_interactive:
        display.show()
        return 0

    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
