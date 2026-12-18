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
        description="Retail brand high-value store operations analytics."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument(
        "--no-interactive", action="store_true", help="print the table once and exit"
    )
    return parser.parse_args(argv)


def run(argv=None, input_func=input, output_func=print):
    args = parse_args(argv)

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    display = DataDisplay()
    display.load_processed_data(processed)

    if processed.empty:
        output_func("No high-value store records remain after filtering and cleansing.")
        return 0

    output_func(
        f"Processed {len(processed)} transaction rows across "
        f"{processed['store_id'].nunique()} high-value stores."
    )

    if args.no_interactive:
        output_func(display.render_table())
    else:
        display.run_interactive(input_func=input_func, output_func=output_func)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(run())
    except Exception as exc:  # top-level error reporting
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
