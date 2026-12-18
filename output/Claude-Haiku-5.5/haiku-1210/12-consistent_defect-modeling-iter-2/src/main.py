"""Command-line entry point.

Usage (from the project root):
    python -m src.main [--stores N] [--sales N] [--segment NAME]
                       [--start YYYY-MM-DD] [--end YYYY-MM-DD]
                       [--stats] [--interactive]
"""

import argparse
import sys

from src.data_generator import DataGenerator
from src.data_processor import DataProcessor
from src.display import DataDisplay


def build_parser():
    parser = argparse.ArgumentParser(
        description="Operational analytics for high-value retail brand stores."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--segment", default=None, help="filter by RFM segment type")
    parser.add_argument("--start", default=None, help="start date (YYYY-MM-DD, inclusive)")
    parser.add_argument("--end", default=None, help="end date (YYYY-MM-DD, inclusive)")
    parser.add_argument("--stats", action="store_true", help="print segment statistics")
    parser.add_argument("--interactive", action="store_true", help="start interactive query mode")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    display = DataDisplay()
    display.load_processed_data(processed)
    try:
        display.set_filters(args.segment, args.start, args.end)
    except (ValueError, TypeError) as exc:
        print(f"error: invalid date filter: {exc}")
        return 1

    print(f"Processed {len(processed)} transaction row(s) for high-value stores.")
    print(display.format_table(display.current_view()))

    if args.stats:
        print()
        print("Segment statistics:")
        print(display.format_stats())

    if args.interactive:
        print()
        display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
