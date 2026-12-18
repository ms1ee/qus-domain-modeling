"""Command-line entry point for the high-value store operations analytics tool."""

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
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--stores", type=int, default=10,
                        help="number of simulated stores (default: 10)")
    parser.add_argument("--sales", type=int, default=100,
                        help="number of simulated sales rows (default: 100)")
    parser.add_argument("--no-interactive", action="store_true",
                        help="print the result table and exit without interactive queries")
    return parser.parse_args(argv)


def run(stores, sales, interactive=True, input_func=input):
    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(stores, sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    if result.empty:
        print("No High Value store transactions remain after cleansing.")
        return 1

    display = DataDisplay()
    display.load_processed_data(result)
    if interactive:
        display.run_interactive(input_func)
    return 0


def main(argv=None):
    args = parse_args(argv)
    return run(args.stores, args.sales, interactive=not args.no_interactive)


if __name__ == "__main__":
    sys.exit(main())
