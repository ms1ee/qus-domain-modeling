"""Command-line entry point for the high-value store operations analytics tool.

Run with:  python src/main.py [--stores N] [--sales N]
"""

import argparse
import sys

import pandas as pd

from data_generator import DataGenerator
from data_processor import DataProcessor, SEGMENT_NAMES
from display import DataDisplay


HELP_TEXT = """Commands:
  show                      show the current filtered table
  segments                  show segment statistics (store and amount proportions)
  segment <name>            filter by RFM segment type, e.g. segment High-Value Customer
  segment none              clear the segment filter
  dates <start> <end>       filter by transaction date range (YYYY-MM-DD); use - to skip a bound
  reset                     clear all filters
  help                      show this help
  quit                      exit
"""


def _parse_date(text):
    if text is None or text.strip() in ("", "-"):
        return None
    return pd.to_datetime(text.strip(), format="%Y-%m-%d")


def _match_segment(name):
    lowered = name.strip().lower()
    for seg in SEGMENT_NAMES:
        if seg.lower() == lowered:
            return seg
    return None


def run_interactive(processor: DataProcessor, display: DataDisplay):
    print(HELP_TEXT)
    display.show_table()
    while True:
        try:
            line = input("\nanalytics> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line:
            continue
        cmd, _, arg = line.partition(" ")
        cmd = cmd.lower()
        arg = arg.strip()

        try:
            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                print(HELP_TEXT)
            elif cmd == "show":
                display.show_table()
            elif cmd == "segments":
                stats = processor.segment_statistics()
                print(stats.to_string(index=False) if not stats.empty else "No data.")
            elif cmd == "segment":
                if arg.lower() in ("", "none", "all"):
                    display.filter_by_segment(None)
                else:
                    seg = _match_segment(arg)
                    if seg is None:
                        print("Unknown segment. Valid segments:")
                        for s in SEGMENT_NAMES:
                            print(f"  - {s}")
                        continue
                    display.filter_by_segment(seg)
                print(f"Active filters: {display.get_active_filters()}")
                display.show_table()
            elif cmd == "dates":
                parts = arg.split()
                if len(parts) != 2:
                    print("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                start = _parse_date(parts[0])
                end = _parse_date(parts[1])
                display.filter_by_date_range(start, end)
                print(f"Active filters: {display.get_active_filters()}")
                display.show_table()
            elif cmd == "reset":
                display.clear_filters()
                print("Filters cleared.")
                display.show_table()
            else:
                print(f"Unknown command: {cmd}. Type 'help' for the command list.")
        except (ValueError, TypeError) as exc:
            print(f"Invalid input: {exc}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="High-value retail store operations analytics")
    parser.add_argument("--stores", type=int, default=30, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=300, help="number of simulated sales rows")
    args = parser.parse_args(argv)

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store records remain after extraction and cleansing.")
        return 0

    display = DataDisplay()
    display.load_processed_data(processed)
    run_interactive(processor, display)
    return 0


if __name__ == "__main__":
    sys.exit(main())
