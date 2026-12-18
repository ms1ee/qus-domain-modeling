"""Command-line entry point: generate data, process it, and display results."""

import argparse
import sys

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay


def build_parser():
    parser = argparse.ArgumentParser(description="High-value store operations analytics")
    parser.add_argument("--stores", type=int, default=50, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=1000, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=None, help="random seed for data generation")
    parser.add_argument("--segment", type=str, default=None, help="filter by segment type")
    parser.add_argument("--start-date", dest="start_date", type=str, default=None, help="YYYY-MM-DD")
    parser.add_argument("--end-date", dest="end_date", type=str, default=None, help="YYYY-MM-DD")
    parser.add_argument("--stats", action="store_true", help="print segment statistics")
    parser.add_argument("--batch", action="store_true", help="non-interactive output only")
    return parser


def print_filtered(display, segment, start, end):
    filtered = display.filter_data(segment=segment, start_date=start, end_date=end)
    table = display.build_display_table(filtered)
    print(display.render_table(table))
    print(f"\nRows: {len(table)}")
    return table


def interactive_loop(display):
    segment = None
    start = None
    end = None

    while True:
        print("\n==== Filters ====")
        print(f"Segment    : {segment or 'ALL'}")
        print(f"Start date : {start or 'ANY'}")
        print(f"End date   : {end or 'ANY'}")
        print("\n1) Filter by segment type")
        print("2) Filter by date range")
        print("3) Clear filters")
        print("4) Show segment statistics")
        print("0) Quit")
        try:
            choice = input("Select option: ").strip()
        except EOFError:
            print()
            break

        if choice == "0":
            break
        elif choice == "1":
            print("Segment types:")
            for name in display.available_segments():
                print(f"  - {name}")
            try:
                value = input("Enter segment type (blank to cancel): ").strip()
            except EOFError:
                break
            if not value:
                continue
            matched = [s for s in display.available_segments() if s.lower() == value.lower()]
            if not matched:
                print("Unknown segment type.")
                continue
            segment = matched[0]
        elif choice == "2":
            try:
                s_in = input("Start date YYYY-MM-DD (blank for none): ").strip()
                e_in = input("End date YYYY-MM-DD (blank for none): ").strip()
            except EOFError:
                break
            try:
                if s_in:
                    display_start = display_start_check(s_in)
                    start = s_in
                else:
                    start = None
                if e_in:
                    display_start_check(e_in)
                    end = e_in
                else:
                    end = None
            except ValueError as exc:
                print(exc)
                continue
        elif choice == "3":
            segment = None
            start = None
            end = None
        elif choice == "4":
            print(display.render_segment_statistics())
            continue
        else:
            print("Unknown option.")
            continue

        try:
            print_filtered(display, segment, start, end)
        except ValueError as exc:
            print(exc)


def display_start_check(value):
    from display import _to_timestamp

    return _to_timestamp(value)


def main(argv=None):
    args = build_parser().parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store transactions remain after integration and cleansing.")
        return 1

    display = DataDisplay()
    display.load_processed_data(processed)

    print(f"Processed {len(processed)} transaction rows.")

    try:
        if args.batch:
            print_filtered(display, args.segment, args.start_date, args.end_date)
            if args.stats:
                print("\nSegment statistics:")
                print(display.render_segment_statistics(
                    display.filter_data(args.segment, args.start_date, args.end_date)
                ))
            return 0

        if args.segment or args.start_date or args.end_date or args.stats:
            print_filtered(display, args.segment, args.start_date, args.end_date)
            if args.stats:
                print("\nSegment statistics:")
                print(display.render_segment_statistics(
                    display.filter_data(args.segment, args.start_date, args.end_date)
                ))

        interactive_loop(display)
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
