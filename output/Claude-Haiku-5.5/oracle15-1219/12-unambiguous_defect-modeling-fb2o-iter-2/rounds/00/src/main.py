"""Command-line entry point for the high-value store operations analytics tool."""

import argparse

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay

HELP_TEXT = """Commands:
  show                      Show the current filtered table
  segments                  List available segment types
  stats                     Show segment store/amount proportions
  segment <name>            Filter by segment type (e.g. segment High-Value Customer)
  dates <start> <end>       Filter by transaction date range (YYYY-MM-DD)
  reset                     Clear all filters
  help                      Show this help
  quit                      Exit
"""


def build_parser():
    parser = argparse.ArgumentParser(description="High-value retail store operations analytics")
    parser.add_argument("--stores", type=int, default=50, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=500, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=42, help="random seed for data simulation")
    return parser


def _print_stats(processor, processed):
    stats = processor.segment_statistics(processed)
    if stats.empty:
        print("No segment statistics available.")
        return
    display_stats = stats.copy()
    for col in ["store_count_proportion", "amount_contribution_proportion"]:
        display_stats[col] = (display_stats[col] * 100).round(2).astype(str) + "%"
    display_stats["amount"] = display_stats["amount"].round(2)
    print(display_stats.to_string(index=False))


def _resolve_segment(name, available):
    for seg in available:
        if seg.lower() == name.strip().lower():
            return seg
    return None


def run_interactive(display, processor, processed):
    print(HELP_TEXT)
    display.print_table()
    while True:
        try:
            line = input("\nquery> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line:
            continue

        parts = line.split(maxsplit=1)
        cmd = parts[0].lower()
        arg = parts[1] if len(parts) > 1 else ""

        try:
            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                print(HELP_TEXT)
            elif cmd == "show":
                display.print_table()
            elif cmd == "segments":
                for seg in display.available_segments():
                    print(f"  - {seg}")
            elif cmd == "stats":
                _print_stats(processor, processed)
            elif cmd == "segment":
                if not arg:
                    display.set_segment_filter(None)
                    print("Segment filter cleared.")
                else:
                    resolved = _resolve_segment(arg, display.available_segments())
                    if resolved is None:
                        print(f"Unknown segment: {arg}")
                        continue
                    display.set_segment_filter(resolved)
                display.print_table()
            elif cmd == "dates":
                tokens = arg.split()
                if len(tokens) != 2:
                    print("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                display.set_date_range(tokens[0], tokens[1])
                display.print_table()
            elif cmd == "reset":
                display.reset_filters()
                display.print_table()
            else:
                print(f"Unknown command: {cmd}. Type 'help' for options.")
        except ValueError as exc:
            print(f"Invalid input: {exc}")


def main(argv=None):
    args = build_parser().parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store transactions found after filtering and cleansing.")
        return 0

    display = DataDisplay()
    display.load_processed_data(processed)

    print(f"Processed {len(processed)} transaction rows across "
          f"{processed['store_id'].nunique()} high-value stores.")
    _print_stats(processor, processed)
    run_interactive(display, processor, processed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
