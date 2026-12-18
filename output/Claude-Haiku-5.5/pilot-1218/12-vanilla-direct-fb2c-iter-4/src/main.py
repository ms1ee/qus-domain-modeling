"""Command-line entry point.

Run from project root with: python -m src.main
or directly with:           python src/main.py
"""

import argparse
import os
import sys

try:
    from .data_generator import DataGenerator
    from .data_processor import DataProcessor
    from .display import DataDisplay
except ImportError:  # executed as a script or imported as top-level module
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from data_generator import DataGenerator
    from data_processor import DataProcessor
    from display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=42, help="random seed for data generation")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    print("Generating simulated data...")
    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    print("Processing data (extraction, cleansing, RFM, STL, tagging)...")
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store records remain after filtering.")
        return 0

    stats = processor.segment_statistics(processed)
    display_stats = stats.copy()
    display_stats["store_ratio"] = display_stats["store_ratio"].map(lambda v: f"{v:.1%}")
    display_stats["amount_ratio"] = display_stats["amount_ratio"].map(lambda v: f"{v:.1%}")
    display_stats["amount_total"] = display_stats["amount_total"].map(lambda v: f"{v:,.2f}")
    print("\nSegment statistics:")
    print(display_stats.to_string(index=False))
    print()

    display = DataDisplay()
    display.load_processed_data(processed)
    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
