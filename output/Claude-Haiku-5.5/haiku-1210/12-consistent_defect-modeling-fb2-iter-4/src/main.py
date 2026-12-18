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
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=42, help="random seed for data generation")
    parser.add_argument("--segment", type=str, default=None, help="filter by segment type")
    parser.add_argument("--start", type=str, default=None, help="start date YYYY-MM-DD")
    parser.add_argument("--end", type=str, default=None, help="end date YYYY-MM-DD")
    parser.add_argument("--interactive", action="store_true", help="start interactive query mode")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    display = DataDisplay()
    display.load_processed_data(processed)

    if processed.empty:
        print("No high-value store records available after processing.")
    else:
        print("Segment statistics:")
        print(display.render_segment_statistics())
        print()

    filtered = display.filter_data(args.segment, args.start, args.end)
    print(display.render_table(filtered))

    if args.interactive:
        display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
