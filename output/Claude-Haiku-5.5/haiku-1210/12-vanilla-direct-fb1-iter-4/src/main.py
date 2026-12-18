"""Command-line entry point for the high-value store operations analytics tool."""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_generator import DataGenerator  # noqa: E402
from data_processor import DataProcessor  # noqa: E402
from display import DataDisplay  # noqa: E402


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=42, help="random seed for data generation")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="print the full result table and exit",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    try:
        generator = DataGenerator(seed=args.seed)
        store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

        processor = DataProcessor()
        processor.load_data(store_df, sales_df, warehouse_df)
        processed = processor.process_all()

        display = DataDisplay()
        display.load_processed_data(processed)

        if args.no_interactive:
            print(display.render_table(display.current_result()))
        else:
            display.run_interactive()
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
