"""Command-line entry point: python -m src.main"""

import argparse
import sys

from src.data_generator import DataGenerator
from src.data_processor import DataProcessor
from src.display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (RFM + STL)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=42, help="random seed for data generation")
    parser.add_argument(
        "--non-interactive",
        action="store_true",
        help="print results and exit without the interactive query prompt",
    )
    return parser.parse_args(argv)


def run(argv=None, input_func=input, output_func=print):
    args = parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    display = DataDisplay()
    display.load_processed_data(processed)

    output_func(
        f"Loaded {len(store_df)} stores, {len(sales_df)} raw sales rows, "
        f"{len(warehouse_df)} warehouses."
    )
    output_func(f"Processed high-value transactions: {len(processed)}")

    if processed.empty:
        output_func("No high-value transactions remain after cleansing.")
        return 0

    output_func("\nSegment statistics:")
    output_func(display.render_statistics())
    output_func("")
    output_func(display.render_table())
    output_func("")

    if not args.non_interactive:
        display.interactive_session(input_func=input_func, output_func=output_func)
    return 0


if __name__ == "__main__":
    sys.exit(run())
