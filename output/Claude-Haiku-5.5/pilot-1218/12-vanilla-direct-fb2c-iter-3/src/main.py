"""Command-line entry point for the high-value store operations analytics tool."""

import argparse
import sys

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay


HELP_TEXT = """Commands:
  show                          Show the current filtered table
  segments                      List available RFM segment types
  stats                         Show segment store-count and amount proportions
  filter segment <name>         Filter table by segment type (e.g. High-Value Customer)
  filter date <start> <end>     Filter by transaction date range (YYYY-MM-DD)
  filter clear                  Clear all filters
  help                          Show this help
  quit                          Exit
"""


def run_cli(display):
    print("Table:")
    print(display.render_table())
    print()
    print("Type 'help' for commands.")
    while True:
        try:
            line = input("store-analytics> ")
        except EOFError:
            print()
            break
        tokens = line.strip().split()
        if not tokens:
            continue
        cmd = tokens[0].lower()
        try:
            if cmd in ("quit", "exit"):
                break
            elif cmd == "help":
                print(HELP_TEXT)
            elif cmd == "show":
                print(display.render_table())
            elif cmd == "segments":
                for seg in display.segment_types():
                    print(seg)
            elif cmd == "stats":
                print(display.render_statistics())
            elif cmd == "filter" and len(tokens) >= 2:
                sub = tokens[1].lower()
                if sub == "segment" and len(tokens) >= 3:
                    display.set_segment_filter(" ".join(tokens[2:]))
                    print(display.render_table())
                elif sub == "date" and len(tokens) == 4:
                    display.set_date_filter(tokens[2], tokens[3])
                    print(display.render_table())
                elif sub == "clear":
                    display.reset_filters()
                    print(display.render_table())
                else:
                    print("Invalid filter command. Type 'help'.")
            else:
                print("Unknown command. Type 'help'.")
        except ValueError as exc:
            print(f"Error: {exc}")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="High-value store operations analytics")
    parser.add_argument("--stores", type=int, default=50, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=1000, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=42, help="random seed for simulated data")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store transactions remain after processing.")
        return 0

    display = DataDisplay()
    display.load_processed_data(processed)
    print(f"Processed {len(processed)} transaction rows.")
    run_cli(display)
    return 0


if __name__ == "__main__":
    sys.exit(main())
