"""Command-line entry point. Run with: python src/main.py"""

import argparse

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales records")
    parser.add_argument("--seed", type=int, default=42, help="random seed for simulated data")
    parser.add_argument("--segment", type=str, default=None, help="initial RFM segment filter")
    parser.add_argument("--start", type=str, default=None, help="initial start date (YYYY-MM-DD)")
    parser.add_argument("--end", type=str, default=None, help="initial end date (YYYY-MM-DD)")
    parser.add_argument("--no-interactive", action="store_true", help="print the table and exit")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store transactions remain after extraction and cleansing.")
        return 0

    display = DataDisplay()
    display.load_processed_data(processed)

    print("Segment statistics:")
    print(display.render_statistics(processor.segment_statistics(processed)))
    print()

    if args.segment:
        display.set_segment_filter(args.segment)
    if args.start or args.end:
        display.set_date_range(args.start, args.end)

    if args.no_interactive:
        print(display.render_table())
        return 0

    display.interactive_query()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
