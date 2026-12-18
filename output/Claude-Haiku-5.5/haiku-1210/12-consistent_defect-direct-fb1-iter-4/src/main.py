"""Command-line entry point for the high-value store operations analytics tool."""

import argparse
import sys

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay


HELP_TEXT = """Commands:
  segment <name>        filter by segment type (e.g. segment High-Value Customer)
  dates <start> <end>   filter by date range (YYYY-MM-DD); use - to skip a bound
  reset                 clear all filters
  stats                 show segment statistics for the full data set
  show                  show the table with current filters
  help                  show this help
  quit                  exit
"""


def apply_filters(display, segment=None, start=None, end=None):
    view = display.filter_by_segment(segment) if segment else display._get_data()
    if start or end:
        view = display.filter_by_date_range(start, end, df=view)
    return view


def print_stats(display, df=None):
    stats = display.segment_statistics(df)
    if stats.empty:
        print("No segment statistics available.")
    else:
        print(stats.to_string(index=False))


def interactive_loop(display, segment=None, start=None, end=None):
    print(HELP_TEXT)
    try:
        view = apply_filters(display, segment, start, end)
        print(display.format_table(view))
    except ValueError as exc:
        print(f"Invalid filter: {exc}")

    while True:
        try:
            line = input("query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break

        parts = line.strip().split()
        if not parts:
            continue
        cmd = parts[0].lower()

        if cmd in ("quit", "exit", "q"):
            break
        if cmd == "help":
            print(HELP_TEXT)
            continue
        if cmd == "reset":
            segment, start, end = None, None, None
        elif cmd == "segment":
            if len(parts) < 2:
                print("Usage: segment <name>")
                continue
            segment = " ".join(parts[1:])
        elif cmd == "dates":
            if len(parts) != 3:
                print("Usage: dates <start> <end>  (use - to skip a bound)")
                continue
            start = None if parts[1] == "-" else parts[1]
            end = None if parts[2] == "-" else parts[2]
        elif cmd == "stats":
            print_stats(display)
            continue
        elif cmd == "show":
            pass
        else:
            print("Unknown command. Type 'help' for the list of commands.")
            continue

        try:
            view = apply_filters(display, segment, start, end)
            print(
                f"Filters: segment={segment or 'all'}, start={start or '-'}, end={end or '-'}"
            )
            print(display.format_table(view))
        except ValueError as exc:
            print(f"Invalid filter: {exc}")


def build_parser():
    parser = argparse.ArgumentParser(description="High-value retail store operations analytics")
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=42, help="random seed for simulated data")
    parser.add_argument("--segment", type=str, default=None, help="filter by segment type")
    parser.add_argument("--start", type=str, default=None, help="start date (YYYY-MM-DD)")
    parser.add_argument("--end", type=str, default=None, help="end date (YYYY-MM-DD)")
    parser.add_argument("--stats", action="store_true", help="print segment statistics")
    parser.add_argument("--interactive", action="store_true", help="start interactive query mode")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    display = DataDisplay()
    display.load_processed_data(processed)

    if processed.empty:
        print("No high-value store records remain after cleansing and filtering.")
        return 0

    try:
        view = apply_filters(display, args.segment, args.start, args.end)
    except ValueError as exc:
        print(f"Invalid filter: {exc}")
        return 1

    print(display.format_table(view))

    if args.stats:
        print()
        print_stats(display)

    if args.interactive:
        print()
        interactive_loop(display, args.segment, args.start, args.end)

    return 0


if __name__ == "__main__":
    sys.exit(main())
