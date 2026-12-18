"""Command-line entry point for the high-value store operations analytics tool."""

import argparse
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_generator import DataGenerator  # noqa: E402
from data_processor import DataProcessor  # noqa: E402
from display import DataDisplay  # noqa: E402

HELP_TEXT = """Commands:
  table                         show all high-value store records
  segment <name>                filter by RFM segment type (e.g. High-Value Customer)
  dates <YYYY-MM-DD> <YYYY-MM-DD>   filter by transaction date range
  types                         list available segment types
  stats                         show segment store-share and amount-contribution statistics
  reset                         clear all filters
  help                          show this help
  quit                          exit"""


def build_parser():
    parser = argparse.ArgumentParser(description="Retail brand high-value store operations analytics")
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales records")
    parser.add_argument("--seed", type=int, default=42, help="random seed for simulated data")
    parser.add_argument("--no-interactive", action="store_true", help="print results and exit")
    return parser


def interactive_loop(display, segment=None, start=None, end=None):
    print(HELP_TEXT)
    display.show(segment=segment, start_date=start, end_date=end)
    while True:
        try:
            line = input("query> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line:
            continue
        cmd, _, arg = line.partition(" ")
        cmd = cmd.lower()
        arg = arg.strip()

        if cmd in ("quit", "exit", "q"):
            break
        elif cmd == "help":
            print(HELP_TEXT)
            continue
        elif cmd == "types":
            for name in display.get_segment_types():
                print(name)
            continue
        elif cmd == "stats":
            print(display.format_segment_statistics())
            continue
        elif cmd == "reset":
            segment, start, end = None, None, None
        elif cmd == "segment":
            if not arg:
                print("Usage: segment <name>")
                continue
            known = [s.lower() for s in display.get_segment_types()]
            if arg.lower() not in known:
                print(f"Unknown segment '{arg}'. Use 'types' to list available segments.")
                continue
            segment = arg
        elif cmd == "dates":
            parts = arg.split()
            if len(parts) != 2:
                print("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                continue
            try:
                start_ts = pd.to_datetime(parts[0])
                end_ts = pd.to_datetime(parts[1])
            except (ValueError, TypeError):
                print("Invalid date format. Use YYYY-MM-DD.")
                continue
            if start_ts > end_ts:
                print("Start date must not be after end date.")
                continue
            start, end = parts[0], parts[1]
        elif cmd == "table":
            pass
        else:
            print(f"Unknown command '{cmd}'. Type 'help' for options.")
            continue

        display.show(segment=segment, start_date=start, end_date=end)
    return 0


def main(argv=None):
    args = build_parser().parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store records remain after cleansing.")
        return 0

    display = DataDisplay()
    display.load_processed_data(processed)

    print(f"Processed {len(processed)} transaction rows across "
          f"{processed['store_id'].nunique()} high-value stores.")

    if args.no_interactive:
        display.show()
        return 0

    return interactive_loop(display)


if __name__ == "__main__":
    sys.exit(main())
