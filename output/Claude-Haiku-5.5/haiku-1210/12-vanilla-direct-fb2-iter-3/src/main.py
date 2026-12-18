"""Command-line entry point for the high-value store operations analytics tool."""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_generator import DataGenerator  # noqa: E402
from data_processor import DataProcessor  # noqa: E402
from display import DataDisplay  # noqa: E402

HELP_TEXT = """Commands:
  all                       Show all high-value transactions
  segments                  List available RFM segment types
  segment <name>            Filter by segment type (e.g. segment High-Value Customer)
  dates <start> <end>       Filter by transaction date range (YYYY-MM-DD; use - to skip a bound)
  summary                   Show store-count and amount-contribution proportions per segment
  help                      Show this help
  quit                      Exit"""


def run_interactive(display):
    print(HELP_TEXT)
    display.display()
    while True:
        try:
            raw = input("\nquery> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not raw:
            continue

        parts = raw.split()
        command = parts[0].lower()
        args = parts[1:]

        try:
            if command in ("quit", "exit"):
                break
            elif command == "help":
                print(HELP_TEXT)
            elif command == "all":
                display.reset_filters()
                display.display()
            elif command == "segments":
                segs = display.available_segments()
                print("\n".join(segs) if segs else "No segments available.")
            elif command == "segment":
                name = " ".join(args).strip()
                if not name:
                    print("Usage: segment <name>")
                    continue
                matches = [s for s in display.available_segments() if s.lower() == name.lower()]
                if not matches:
                    print(f"Unknown segment '{name}'. Use 'segments' to list valid names.")
                    continue
                filtered = display.filter_by_segment(matches[0])
                print(f"Segment: {matches[0]} ({len(filtered)} rows)")
                display.display(filtered)
            elif command == "dates":
                if len(args) != 2:
                    print("Usage: dates <start> <end>")
                    continue
                start = None if args[0] == "-" else args[0]
                end = None if args[1] == "-" else args[1]
                filtered = display.filter_by_date_range(start, end)
                print(f"Date range {args[0]} .. {args[1]} ({len(filtered)} rows)")
                display.display(filtered)
            elif command == "summary":
                display.display_summary()
            else:
                print(f"Unknown command '{command}'. Type 'help' for options.")
        except ValueError as exc:
            print(f"Error: {exc}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="High-value store operations analytics")
    parser.add_argument("--stores", type=int, default=50, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=1000, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=42, help="random seed for simulated data")
    args = parser.parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store transactions remain after filtering and cleansing.")
        return 0

    display = DataDisplay()
    display.load_processed_data(processed)
    run_interactive(display)
    return 0


if __name__ == "__main__":
    sys.exit(main())
