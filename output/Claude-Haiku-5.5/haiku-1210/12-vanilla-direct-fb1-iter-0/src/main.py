"""Command-line entry point: generate data, process, display and query interactively."""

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
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=42, help="random seed for simulated data")
    parser.add_argument("--no-interactive", action="store_true", help="only print the table and statistics")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    if result.empty:
        print("No high-value store transactions remain after filtering and cleansing.")
        return 1

    stats = processor.segment_statistics(result)
    display = DataDisplay()
    display.load_processed_data(result)

    print("=== Segment Statistics ===")
    print(display.render_stats(stats))
    print()
    print("=== Store Operations Table ===")
    print(display.render_table())

    if not args.no_interactive:
        display.interactive_session(stats_df=stats)
    return 0


if __name__ == "__main__":
    sys.exit(main())
