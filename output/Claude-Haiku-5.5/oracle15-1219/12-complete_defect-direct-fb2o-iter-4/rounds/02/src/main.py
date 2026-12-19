"""Command-line entry point for high-value retail store operations analytics."""

import argparse
import sys

try:
    from .data_generator import DataGenerator
    from .data_processor import DataProcessor
    from .display import DataDisplay
except ImportError:  # executed as a plain script
    import os

    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from data_generator import DataGenerator  # type: ignore
    from data_processor import DataProcessor  # type: ignore
    from display import DataDisplay  # type: ignore


HELP_TEXT = """Commands:
  help                         Show this help
  show                         Show the table with current filters
  segments                     List available RFM segment types
  segment <name>               Filter by segment type (no name clears the filter)
  dates <YYYY-MM-DD> <YYYY-MM-DD>
                               Filter by transaction date range (no args clears it)
  reset                        Clear all filters
  stats                        Show segment store-count and amount proportions
  quit                         Exit"""


def resolve_segment(name, known):
    for seg in known:
        if seg.lower() == name.strip().lower():
            return seg
    return None


def run_interactive(display, processor, processed):
    print(HELP_TEXT)
    display.show()
    known = display.get_segment_types()
    while True:
        try:
            line = input("store-ops> ").strip()
        except (EOFError, KeyboardInterrupt):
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
        elif cmd == "show":
            display.show()
        elif cmd == "segments":
            for seg in known:
                print(f"  - {seg}")
        elif cmd == "segment":
            if not arg:
                display.filter_by_segment(None)
                display.show()
            else:
                resolved = resolve_segment(arg, known)
                if resolved is None:
                    print(f"Unknown segment type: '{arg}'. Use 'segments' to list valid types.")
                    continue
                display.filter_by_segment(resolved)
                display.show()
        elif cmd == "dates":
            tokens = arg.split()
            try:
                if not tokens:
                    display.filter_by_date_range(None, None)
                elif len(tokens) == 2:
                    display.filter_by_date_range(tokens[0], tokens[1])
                else:
                    print("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                    continue
                display.show()
            except ValueError as exc:
                print(f"Invalid date range: {exc}")
        elif cmd == "reset":
            display.reset_filters()
            display.show()
        elif cmd == "stats":
            display.show_statistics(processor.segment_statistics(processed))
        else:
            print(f"Unknown command: '{cmd}'. Type 'help' for the command list.")


def main(argv=None):
    parser = argparse.ArgumentParser(description="High-value retail store operations analytics")
    parser.add_argument("--stores", type=int, default=20, help="Number of simulated stores")
    parser.add_argument("--sales", type=int, default=300, help="Number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=None, help="Random seed for data generation")
    parser.add_argument(
        "--no-interactive", action="store_true", help="Print the table and statistics, then exit"
    )
    args = parser.parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    display = DataDisplay()
    display.load_processed_data(processed)

    if processed.empty:
        print("No high-value store records remain after processing.")
        return 0

    if args.no_interactive:
        display.show()
        print()
        display.show_statistics(processor.segment_statistics(processed))
        return 0

    run_interactive(display, processor, processed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
