"""Command-line entry point. Run from the project root: python -m src.main"""

import argparse

from src.data_generator import DataGenerator
from src.data_processor import DataProcessor
from src.display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--segment", type=str, default=None, help="initial RFM segment filter")
    parser.add_argument("--start", type=str, default=None, help="initial start date (YYYY-MM-DD)")
    parser.add_argument("--end", type=str, default=None, help="initial end date (YYYY-MM-DD)")
    parser.add_argument(
        "--non-interactive",
        action="store_true",
        help="print the filtered table once and exit",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    display = DataDisplay()
    display.load_processed_data(processed)

    if args.segment:
        display.set_segment_filter(args.segment)
    if args.start or args.end:
        if not (args.start and args.end):
            raise SystemExit("Both --start and --end must be provided together.")
        display.set_date_range(args.start, args.end)

    if args.non_interactive:
        print(display.render_segment_statistics())
        print()
        print(display.render_table())
    else:
        print(display.render_segment_statistics())
        print()
        display.run_interactive()


if __name__ == "__main__":
    main()
