"""Command-line entry point: generate data, process it, and display results."""

import argparse
import sys

try:
    from .data_generator import DataGenerator
    from .data_processor import DataProcessor
    from .display import DataDisplay
except ImportError:
    from data_generator import DataGenerator
    from data_processor import DataProcessor
    from display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (CLI)."
    )
    parser.add_argument("--stores", type=int, default=50, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=2000, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=42, help="random seed for simulated data")
    parser.add_argument(
        "--batch",
        action="store_true",
        help="print the table and statistics once and exit (no interactive mode)",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    print("[1/4] Generating simulated multi-source data...")
    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    print("[2/4] Extracting, cleansing and joining data...")
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)

    print("[3/4] Computing RFM, STL decomposition, value tags and segments...")
    processed = processor.process_all()
    print(f"      Processed rows: {len(processed)}")

    print("[4/4] Preparing display...")
    display = DataDisplay()
    display.load_processed_data(processed)

    if args.batch:
        display.render()
        print()
        display.render_statistics()
        return 0

    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
