"""Command-line entry point: generate data, process it, and display results."""

import argparse
import sys

try:
    from src.data_generator import DataGenerator
    from src.data_processor import DataProcessor
    from src.display import DataDisplay
except ImportError:  # executed directly from within the src/ directory
    from data_generator import DataGenerator
    from data_processor import DataProcessor
    from display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Retail brand high-value store operations analytics."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=None, help="random seed for simulated data")
    parser.add_argument("--no-interactive", action="store_true",
                        help="print the table and exit without the interactive prompt")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store transactions remain after filtering and cleansing.")
        return 1

    stats = DataProcessor.segment_statistics(processed)
    print("RFM segment statistics:")
    print(stats.to_string(index=False))
    print()

    display = DataDisplay()
    display.load_processed_data(processed)

    if args.no_interactive:
        print(display.render_table())
    else:
        display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
