"""Command-line entry point for retail brand high-value store operations analytics."""

import argparse
import sys

try:
    from src.data_generator import DataGenerator
    from src.data_processor import DataProcessor
    from src.display import DataDisplay
except ImportError:
    from data_generator import DataGenerator
    from data_processor import DataProcessor
    from display import DataDisplay


def build_parser():
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--stores", type=int, default=10, help="Number of simulated stores.")
    parser.add_argument("--sales", type=int, default=100, help="Number of simulated sales rows.")
    parser.add_argument("--seed", type=int, default=None, help="Random seed for reproducibility.")
    return parser


def run(argv=None):
    args = build_parser().parse_args(argv)

    print("Generating simulated multi-source data...")
    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    print("Cleansing, integrating and analysing high-value store data...")
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store transactions remain after cleansing. Nothing to display.")
        return 1

    display = DataDisplay()
    display.load_processed_data(processed)
    display.run_interactive()
    return 0


def main():
    return run()


if __name__ == "__main__":
    sys.exit(main())
