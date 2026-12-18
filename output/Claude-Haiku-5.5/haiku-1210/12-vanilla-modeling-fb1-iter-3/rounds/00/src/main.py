"""Command-line entry point for the high-value store operations analytics tool.

Run with:  python src/main.py [--stores N] [--sales N] [--non-interactive]
"""

import argparse

from data_generator import DataGenerator
from data_processor import DataProcessor, SEGMENT_NAMES
from display import DataDisplay


HELP_TEXT = """
Commands:
  show                       Show the table with the current filters
  segments                   List available RFM segment types
  segment <name>             Filter by RFM segment type (e.g. segment High-Value Customer)
  dates <start> <end>        Filter by transaction date range, YYYY-MM-DD (inclusive)
  dates clear                Remove the date range filter
  stats                      Show store-count and amount-contribution proportions per segment
  clear                      Remove all filters
  help                       Show this help
  quit                       Exit
"""


def build_processed_data(num_stores, num_sales):
    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(num_stores, num_sales)
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    return processor.process_all()


def _print_table(display, segment, start, end):
    try:
        display.show(segment_type=segment, start_date=start, end_date=end)
    except ValueError as exc:
        print(f"Error: {exc}")


def interactive_loop(display, segment=None, start=None, end=None):
    print(HELP_TEXT)
    _print_table(display, segment, start, end)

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
        if cmd == "help":
            print(HELP_TEXT)
            continue
        if cmd == "segments":
            print("Available segments:")
            for name in SEGMENT_NAMES:
                print(f"  - {name}")
            continue
        if cmd == "stats":
            try:
                print(display.render_segment_statistics())
            except RuntimeError as exc:
                print(f"Error: {exc}")
            continue
        if cmd == "segment":
            if not arg or arg.lower() in ("all", "none", "clear"):
                segment = None
            else:
                if arg not in SEGMENT_NAMES and arg.lower() not in [s.lower() for s in SEGMENT_NAMES]:
                    print(f"Warning: '{arg}' is not a standard segment type; no rows may match.")
                segment = arg
        elif cmd == "dates":
            parts = arg.split()
            if not parts or parts[0].lower() == "clear":
                start, end = None, None
            elif len(parts) == 2:
                start, end = parts
            else:
                print("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD> | dates clear")
                continue
        elif cmd == "clear":
            segment, start, end = None, None, None
        elif cmd == "show":
            pass
        else:
            print(f"Unknown command: {cmd}. Type 'help' for the command list.")
            continue

        _print_table(display, segment, start, end)


def main():
    parser = argparse.ArgumentParser(
        description="Operational analytics for high-value retail brand stores."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales records")
    parser.add_argument("--segment", default=None, help="initial RFM segment filter")
    parser.add_argument("--start", default=None, help="initial start date (YYYY-MM-DD)")
    parser.add_argument("--end", default=None, help="initial end date (YYYY-MM-DD)")
    parser.add_argument(
        "--non-interactive", action="store_true", help="print the filtered table and exit"
    )
    args = parser.parse_args()

    processed = build_processed_data(args.stores, args.sales)
    display = DataDisplay()
    display.load_processed_data(processed)

    if processed.empty:
        print("No high-value store transactions remain after cleansing.")

    if args.non_interactive:
        _print_table(display, args.segment, args.start, args.end)
        print("\nSegment statistics:")
        print(display.render_segment_statistics())
        return

    interactive_loop(display, args.segment, args.start, args.end)


if __name__ == "__main__":
    main()
