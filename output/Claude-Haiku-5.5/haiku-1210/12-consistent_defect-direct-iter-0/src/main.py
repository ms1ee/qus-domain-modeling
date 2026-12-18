"""Command-line entry point: generate simulated data, process it, and display results.

Usage:
    python -m src.main [--stores N] [--sales N] [--non-interactive]
    python src/main.py [--stores N] [--sales N] [--non-interactive]
"""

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


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument(
        "--non-interactive",
        action="store_true",
        help="print results and exit without the interactive query prompt",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    display = DataDisplay()
    display.load_processed_data(processed)

    if display.data.empty:
        print("No high-value store records remain after filtering and cleansing.")
        return 0

    print("=== Segment Statistics ===")
    print(display.render_statistics())
    print()
    print("=== Store Transactions ===")
    print(display.render())
    print()

    if not args.non_interactive:
        display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
