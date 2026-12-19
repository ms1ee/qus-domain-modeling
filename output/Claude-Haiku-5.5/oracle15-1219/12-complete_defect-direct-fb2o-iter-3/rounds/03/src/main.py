"""Entry point: generate simulated data, run the analytics pipeline, and open the CLI."""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_generator import DataGenerator  # noqa: E402
from data_processor import DataProcessor  # noqa: E402
from display import DataDisplay  # noqa: E402


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics CLI"
    )
    parser.add_argument("--stores", type=int, default=50, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=2000, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=42, help="random seed for data generation")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="only print the table and statistics, skip the interactive query",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    print("[1/4] Generating simulated multi-source data...")
    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)
    print(f"      stores={len(store_df)} sales={len(sales_df)} warehouses={len(warehouse_df)}")

    print("[2/4] Cleansing, integrating and computing analytics...")
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()
    print(f"      processed rows={len(processed)}")

    if processed.empty:
        print("No high-value transactions after cleansing.")
        return 0

    print("[3/4] Segment statistics:")
    stats = processor.segment_statistics(processed)
    print(stats.to_string(index=False))

    print("[4/4] Results:")
    display = DataDisplay()
    display.load_processed_data(processed)

    if not args.no_interactive:
        display.interactive_query()
    return 0


if __name__ == "__main__":
    sys.exit(main())
