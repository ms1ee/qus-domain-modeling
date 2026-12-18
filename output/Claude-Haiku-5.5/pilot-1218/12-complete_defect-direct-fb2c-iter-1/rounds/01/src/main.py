"""Command-line entry point for the retail high-value store analytics tool."""

import argparse

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="High-value store operations analytics")
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=None, help="random seed for simulation")
    parser.add_argument("--segment", type=str, default=None, help="initial segment filter")
    parser.add_argument("--start", type=str, default=None, help="initial start date YYYY-MM-DD")
    parser.add_argument("--end", type=str, default=None, help="initial end date YYYY-MM-DD")
    parser.add_argument("--no-interactive", action="store_true", help="print results and exit")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    display = DataDisplay()
    display.load_processed_data(result)

    if result.empty:
        print("No high-value transaction records were produced.")
        return

    if args.segment:
        if not display.set_segment_filter(args.segment):
            print(f"Unknown segment type: {args.segment}")
    if args.start or args.end:
        if not display.set_date_range(args.start, args.end):
            print("Invalid date range; ignoring date filter.")

    print("=== Segment Statistics ===")
    print(display.segment_statistics().to_string(index=False))
    print()
    print("=== Store Transactions ===")
    print(display.render_table())

    if not args.no_interactive:
        print()
        display.interactive_session()


if __name__ == "__main__":
    main()
