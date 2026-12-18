"""Command-line entry point for the high-value store operations analytics tool."""

import argparse

from data_generator import DataGenerator
from data_processor import DataProcessor, INDUSTRY_PROFILES
from display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument(
        "--sales", type=int, default=100, help="total number of simulated sales records"
    )
    parser.add_argument("--seed", type=int, default=42, help="random seed for simulation")
    parser.add_argument(
        "--profile",
        default="default",
        choices=sorted(INDUSTRY_PROFILES),
        help="RFM industry threshold profile",
    )
    parser.add_argument("--segment", default=None, help="initial segment type filter")
    parser.add_argument("--start", default=None, help="start date filter (YYYY-MM-DD)")
    parser.add_argument("--end", default=None, help="end date filter (YYYY-MM-DD)")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="print filtered results once and exit",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.set_industry_profile(args.profile)
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store transactions remain after extraction and cleansing.")
        return 1

    display = DataDisplay()
    display.load_processed_data(processed)

    try:
        if args.segment:
            display.set_segment_filter(args.segment)
        if args.start or args.end:
            display.set_date_range(args.start, args.end)
    except ValueError as exc:
        print(f"Error: {exc}")
        return 2

    if args.no_interactive:
        filtered = display.filter_data(
            display.segment_filter, display.start_date, display.end_date
        )
        print(f"Rows: {len(filtered)}")
        print(display.render_table(filtered))
        print()
        print("Segment statistics:")
        print(display.segment_statistics(filtered).to_string(index=False))
        return 0

    display.run_interactive()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
