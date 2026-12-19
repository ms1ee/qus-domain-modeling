"""Command-line entry point for the high-value store operations analytics tool."""

import argparse
import sys

import pandas as pd

try:
    from src.data_generator import DataGenerator
    from src.data_processor import DataProcessor, SEGMENT_MAP
    from src.display import DataDisplay, SEGMENT_ORDER
except ImportError:  # executed directly from within src/
    from data_generator import DataGenerator
    from data_processor import DataProcessor, SEGMENT_MAP
    from display import DataDisplay, SEGMENT_ORDER


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="High-value store operations analytics")
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    return parser.parse_args(argv)


def print_help():
    print(
        "Commands:\n"
        "  show                         display the current filtered table\n"
        "  segment <name>               filter by RFM segment type ('all' to clear)\n"
        "  dates <YYYY-MM-DD> <YYYY-MM-DD>  filter by transaction date range ('clear' to reset)\n"
        "  stats                        show segment store-count and amount proportions\n"
        "  segments                     list segment types\n"
        "  help                         show this help\n"
        "  quit                         exit"
    )


def find_segment(name):
    lowered = name.strip().lower()
    for seg in SEGMENT_ORDER:
        if seg.lower() == lowered:
            return seg
    return None


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store records remain after filtering and cleansing.")
        return 0

    display = DataDisplay()
    display.load_processed_data(processed)

    print(
        f"Loaded {len(processed)} transaction rows across "
        f"{processed['store_id'].nunique()} high-value stores."
    )
    print_help()
    print(display.render())

    while True:
        try:
            line = input("\nquery> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line:
            continue

        cmd, _, rest = line.partition(" ")
        cmd = cmd.lower()
        rest = rest.strip()

        if cmd in ("quit", "exit", "q"):
            break
        elif cmd == "help":
            print_help()
        elif cmd == "segments":
            for seg in SEGMENT_ORDER:
                print(f"  {seg}")
        elif cmd == "segment":
            if rest.lower() in ("", "all", "clear"):
                display.set_segment_filter(None)
                print(display.render())
            else:
                seg = find_segment(rest)
                if seg is None:
                    print(f"Unknown segment '{rest}'. Use 'segments' to list valid types.")
                else:
                    display.set_segment_filter(seg)
                    print(display.render())
        elif cmd == "dates":
            parts = rest.split()
            if rest.lower() in ("", "clear", "all"):
                display.set_date_range(None, None)
                print(display.render())
            elif len(parts) == 2:
                try:
                    start = pd.to_datetime(parts[0], format="%Y-%m-%d")
                    end = pd.to_datetime(parts[1], format="%Y-%m-%d")
                except (ValueError, TypeError):
                    print("Dates must use the YYYY-MM-DD format.")
                    continue
                if start > end:
                    print("Start date must not be later than end date.")
                    continue
                display.set_date_range(start, end)
                print(display.render())
            else:
                print("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD> | dates clear")
        elif cmd == "show":
            print(display.render())
        elif cmd == "stats":
            print(display.render_segment_statistics(display.current_view()))
        else:
            print(f"Unknown command '{cmd}'. Type 'help' for the command list.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
