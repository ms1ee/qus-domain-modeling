"""Command-line entry point for the high-value store operations analytics tool."""

import argparse
import sys

try:
    from src.data_generator import DataGenerator
    from src.data_processor import DataProcessor
    from src.display import DataDisplay
except ImportError:  # running directly as `python src/main.py`
    from data_generator import DataGenerator
    from data_processor import DataProcessor
    from display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=None, help="random seed for reproducibility")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="print the full table and statistics without starting the interactive query",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    display = DataDisplay()
    display.load_processed_data(result)

    if result.empty:
        print("No high-value store records available after processing.")
        return 0

    if args.no_interactive:
        print(display.render_table(display.get_data()))
        print()
        print(display.segment_statistics().to_string(index=False))
        return 0

    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
