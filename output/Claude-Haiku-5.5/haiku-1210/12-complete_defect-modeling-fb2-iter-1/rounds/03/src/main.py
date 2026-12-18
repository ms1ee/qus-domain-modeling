"""Command-line entry point: generate data, process it, display and query results."""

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
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument(
        "--no-interactive", action="store_true", help="print results and exit without querying"
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store transactions remain after processing.")
        return 1

    display = DataDisplay()
    display.load_processed_data(processed)

    print("=== Segment Statistics ===")
    print(display.render_statistics())
    print()

    if args.no_interactive:
        print("=== Store Operations Table ===")
        print(display.render_table())
        return 0

    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
