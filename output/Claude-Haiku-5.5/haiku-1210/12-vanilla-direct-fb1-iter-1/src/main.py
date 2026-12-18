"""Command-line entry point for retail high-value store operations analytics."""

import argparse
import sys

try:
    from src.data_generator import DataGenerator
    from src.data_processor import DataProcessor
    from src.display import DataDisplay
except ImportError:  # running as "python src/main.py"
    from data_generator import DataGenerator
    from data_processor import DataProcessor
    from display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=42, help="random seed for simulated data")
    parser.add_argument("--segment", type=str, default=None, help="initial RFM segment filter")
    parser.add_argument("--start", type=str, default=None, help="initial start date (YYYY-MM-DD)")
    parser.add_argument("--end", type=str, default=None, help="initial end date (YYYY-MM-DD)")
    parser.add_argument(
        "--no-interactive", action="store_true", help="print the table once and exit"
    )
    return parser.parse_args(argv)


def run(args):
    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)
    print(
        f"Extracted simulated data: {len(store_df)} stores, "
        f"{len(sales_df)} sales rows, {len(warehouse_df)} warehouses."
    )

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()
    print(f"Processed {len(processed)} high-value transaction rows.")

    display = DataDisplay()
    display.load_processed_data(processed)

    if processed.empty:
        print("No high-value store records available after cleansing.")
        return 0

    if args.no_interactive:
        result = display.apply_filters(args.segment, args.start, args.end)
        print(f"Matched {len(result)} rows")
        print(display.render(display.build_table(result)))
        return 0

    display.run_interactive()
    return 0


def main(argv=None):
    args = parse_args(argv)
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
