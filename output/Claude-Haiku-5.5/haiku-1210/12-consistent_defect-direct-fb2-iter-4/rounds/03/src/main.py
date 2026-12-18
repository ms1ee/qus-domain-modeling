"""Command-line entry point: generate, process, display and query store analytics."""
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
    parser.add_argument("--seed", type=int, default=42, help="random seed for data generation")
    parser.add_argument(
        "--interactive", action="store_true", help="enter interactive query mode after display"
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
    display.load_processed_data(processed)

    if processed.empty:
        print("No high-value store records remain after filtering and cleansing.")
        return 0

    print("=== Segment statistics ===")
    print(display.segment_statistics().to_string(index=False))
    print()
    print("=== High-value store operations table ===")
    print(display.render())

    if args.interactive:
        print()
        display.interactive_query()
    return 0


if __name__ == "__main__":
    sys.exit(main())
