"""Command-line entry point for the retail high-value store operations analytics tool."""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_generator import DataGenerator  # noqa: E402
from data_processor import DataProcessor  # noqa: E402
from display import DataDisplay  # noqa: E402


HELP_TEXT = """Commands:
  help                      Show this help
  segments                  List available RFM segment types
  segment <name>            Filter by segment type (e.g. High-Value Customer)
  dates <start> <end>       Filter by transaction date range (YYYY-MM-DD; use - to skip a bound)
  stats                     Show segment store-count and amount proportions for current view
  reset                     Clear all filters
  show                      Show the current filtered table
  quit                      Exit
"""


def build_processed_data(num_stores, num_sales, seed):
    generator = DataGenerator(seed=seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(num_stores, num_sales)
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    return processor.process_all()


def _apply_filters(display, segment, start, end):
    view = display.data
    if segment is not None:
        view = view[view["segment"] == segment].reset_index(drop=True)
    if start is not None or end is not None:
        view = display.filter_by_date_range(start, end, df=view)
    return view


def interactive_loop(display):
    segment_filter = None
    start_filter = None
    end_filter = None

    print("Interactive query mode. Type 'help' for commands.")
    while True:
        try:
            line = input("store-analytics> ").strip()
        except EOFError:
            print()
            break
        if not line:
            continue

        parts = line.split(maxsplit=1)
        cmd = parts[0].lower()
        arg = parts[1].strip() if len(parts) > 1 else ""

        if cmd in ("quit", "exit", "q"):
            break
        elif cmd == "help":
            print(HELP_TEXT)
            continue
        elif cmd == "segments":
            for name in display.get_segment_types():
                print(f"  - {name}")
            continue
        elif cmd == "segment":
            if not arg:
                print("Usage: segment <name>")
                continue
            matches = [s for s in display.get_segment_types() if s.lower() == arg.lower()]
            if not matches:
                print(f"Unknown segment '{arg}'. Use 'segments' to list options.")
                continue
            segment_filter = matches[0]
        elif cmd == "dates":
            tokens = arg.split()
            if len(tokens) != 2:
                print("Usage: dates <start> <end>")
                continue
            try:
                start_filter = None if tokens[0] == "-" else tokens[0]
                end_filter = None if tokens[1] == "-" else tokens[1]
                if start_filter:
                    _ = __import__("pandas").to_datetime(start_filter)
                if end_filter:
                    _ = __import__("pandas").to_datetime(end_filter)
            except (ValueError, TypeError):
                print("Invalid date format. Use YYYY-MM-DD.")
                start_filter, end_filter = None, None
                continue
        elif cmd == "reset":
            segment_filter = None
            start_filter = None
            end_filter = None
            print("Filters cleared.")
        elif cmd in ("show", "stats"):
            pass
        else:
            print(f"Unknown command '{cmd}'. Type 'help'.")
            continue

        view = _apply_filters(display, segment_filter, start_filter, end_filter)
        filter_desc = []
        if segment_filter:
            filter_desc.append(f"segment={segment_filter}")
        if start_filter or end_filter:
            filter_desc.append(f"dates={start_filter or '-'}..{end_filter or '-'}")
        print(f"Filters: {', '.join(filter_desc) if filter_desc else 'none'} | rows: {len(view)}")

        if cmd == "stats":
            display.print_statistics(view)
        else:
            display.show(view)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics."
    )
    parser.add_argument("--stores", type=int, default=10, help="Number of simulated stores.")
    parser.add_argument("--sales", type=int, default=100, help="Number of simulated sales rows.")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for simulated data.")
    parser.add_argument("--segment", type=str, default=None, help="Initial segment filter.")
    parser.add_argument("--start", type=str, default=None, help="Initial start date (YYYY-MM-DD).")
    parser.add_argument("--end", type=str, default=None, help="Initial end date (YYYY-MM-DD).")
    parser.add_argument("--stats", action="store_true", help="Print segment statistics.")
    parser.add_argument(
        "--no-interactive", action="store_true", help="Print results and exit."
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    print("Generating simulated data and running analytics pipeline...")
    processed = build_processed_data(args.stores, args.sales, args.seed)

    display = DataDisplay()
    display.load_processed_data(processed)

    if processed.empty:
        print("No high-value store transactions remain after filtering and cleansing.")
        return 0

    segment = None
    if args.segment:
        matches = [s for s in display.get_segment_types() if s.lower() == args.segment.lower()]
        if matches:
            segment = matches[0]
        else:
            print(f"Unknown segment '{args.segment}', ignoring segment filter.")

    view = _apply_filters(display, segment, args.start, args.end)
    display.show(view)
    if args.stats:
        print()
        display.print_statistics(view)

    if not args.no_interactive:
        print()
        interactive_loop(display)
    return 0


if __name__ == "__main__":
    sys.exit(main())
