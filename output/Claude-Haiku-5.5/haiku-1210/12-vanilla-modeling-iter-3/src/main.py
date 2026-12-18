"""Command-line entry point.

Run from the project root with:
    python -m src.main --stores 10 --sales 100
"""
import argparse
import sys

from src.data_generator import DataGenerator
from src.data_processor import DataProcessor
from src.display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (CLI)."
    )
    parser.add_argument("--stores", type=int, default=50, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=2000, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=None, help="random seed for reproducible data")
    parser.add_argument("--segment", type=str, default=None, help="initial RFM segment filter")
    parser.add_argument("--start-date", dest="start_date", type=str, default=None,
                        help="initial start date (YYYY-MM-DD)")
    parser.add_argument("--end-date", dest="end_date", type=str, default=None,
                        help="initial end date (YYYY-MM-DD)")
    parser.add_argument("--non-interactive", action="store_true",
                        help="print results once and exit")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    print("[1/4] Generating simulated multi-source data...")
    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    print("[2/4] Integrating, cleansing and computing features...")
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()
    if processed.empty:
        print("No High Value store transactions remain after cleansing.")
        return 1

    print("[3/4] Preparing display...")
    display = DataDisplay()
    display.load_processed_data(processed)

    initial_filters = {
        "segment": args.segment,
        "start_date": args.start_date,
        "end_date": args.end_date,
    }

    print("[4/4] Results:")
    filtered = display.apply_filters(**initial_filters)
    print(display.format_table(filtered))
    print()
    print("Segment statistics:")
    print(display.segment_statistics().to_string(index=False))

    if not args.non_interactive:
        display.run_interactive(**initial_filters)
    return 0


if __name__ == "__main__":
    sys.exit(main())
