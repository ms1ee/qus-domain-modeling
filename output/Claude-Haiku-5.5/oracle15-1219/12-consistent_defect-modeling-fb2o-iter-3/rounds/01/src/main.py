"""Command-line entry point for the high-value store operations analytics tool."""

import argparse

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--stores", type=int, default=20, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=500, help="number of simulated sales rows")
    parser.add_argument("--segment", type=str, default=None, help="filter by RFM segment type")
    parser.add_argument("--start", type=str, default=None, help="start date (YYYY-MM-DD)")
    parser.add_argument("--end", type=str, default=None, help="end date (YYYY-MM-DD)")
    parser.add_argument("--stats", action="store_true", help="print segment statistics")
    parser.add_argument("--interactive", action="store_true", help="start interactive query mode")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store transactions available after processing.")
        return 0

    display = DataDisplay()
    display.load_processed_data(processed)

    if args.interactive:
        display.run_interactive()
        return 0

    view = display._data
    if args.segment:
        view = display.filter_by_segment(args.segment, df=view)
    if args.start or args.end:
        view = display.filter_by_date_range(args.start, args.end, df=view)

    if args.stats:
        print(display.segment_statistics(view).to_string(index=False))
        print()

    display.show(view)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
