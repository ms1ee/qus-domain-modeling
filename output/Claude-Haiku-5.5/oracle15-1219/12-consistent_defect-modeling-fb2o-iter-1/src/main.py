"""Command-line entry point for the high-value retail store operations analytics tool."""

import argparse

import pandas as pd

from data_generator import DataGenerator
from data_processor import DataProcessor, SEGMENT_NAMES, compute_segment_statistics
from display import DataDisplay

HELP_TEXT = """
Commands:
  segments              List valid segment types
  segment <name>        Filter rows by RFM segment type (e.g. segment High-Value Customer)
  date <start> <end>    Filter rows by transaction date range (YYYY-MM-DD)
  clear                 Remove all filters
  stats                 Show segment store-count and amount-contribution proportions
  help                  Show this help
  quit                  Exit
"""


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--num-stores", type=int, default=10, help="Number of simulated stores")
    parser.add_argument("--num-sales", type=int, default=100, help="Number of simulated sales rows")
    parser.add_argument("--segment", default=None, help="Initial segment filter")
    parser.add_argument("--start-date", default=None, help="Initial start date (YYYY-MM-DD)")
    parser.add_argument("--end-date", default=None, help="Initial end date (YYYY-MM-DD)")
    parser.add_argument(
        "--no-interactive", action="store_true", help="Print filtered table once and exit"
    )
    return parser.parse_args(argv)


def resolve_segment(name):
    """Return the canonical segment name matching name (case-insensitive), or None."""
    if name is None:
        return None
    target = name.strip().lower()
    for segment in SEGMENT_NAMES:
        if segment.lower() == target:
            return segment
    return None


def apply_filters(df, segment=None, start=None, end=None):
    out = df
    if segment:
        out = out[out["segment"].astype(str).str.lower() == segment.strip().lower()]
    if start:
        out = out[pd.to_datetime(out["trans_date"]) >= pd.Timestamp(start)]
    if end:
        out = out[pd.to_datetime(out["trans_date"]) <= pd.Timestamp(end)]
    return out.reset_index(drop=True)


def run_interactive(processed, display):
    filters = {"segment": None, "start": None, "end": None}

    def refresh():
        filtered = apply_filters(processed, filters["segment"], filters["start"], filters["end"])
        description = []
        if filters["segment"]:
            description.append(f"segment={filters['segment']}")
        if filters["start"] or filters["end"]:
            description.append(f"dates={filters['start'] or '*'}..{filters['end'] or '*'}")
        print(f"\nFilters: {', '.join(description) if description else 'none'}")
        display.load_processed_data(filtered)

    print(HELP_TEXT)
    refresh()
    while True:
        try:
            line = input("query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break

        cmd = line.strip()
        lower = cmd.lower()
        if not cmd:
            continue
        if lower in ("quit", "exit", "q"):
            break
        if lower == "help":
            print(HELP_TEXT)
            continue
        if lower == "segments":
            for name in SEGMENT_NAMES:
                print(f"  {name}")
            continue
        if lower == "stats":
            display.show_segment_statistics(compute_segment_statistics(processed))
            continue
        if lower == "clear":
            filters = {"segment": None, "start": None, "end": None}
            refresh()
            continue
        if lower.startswith("segment "):
            name = resolve_segment(cmd[len("segment "):])
            if name is None:
                print("Unknown segment type. Use 'segments' to list valid names.")
                continue
            filters["segment"] = name
            refresh()
            continue
        if lower.startswith("date "):
            tokens = cmd.split()
            if len(tokens) != 3:
                print("Usage: date <start YYYY-MM-DD> <end YYYY-MM-DD>")
                continue
            try:
                start = pd.Timestamp(tokens[1])
                end = pd.Timestamp(tokens[2])
            except ValueError:
                print("Invalid date format. Use YYYY-MM-DD.")
                continue
            if start > end:
                print("Start date must not be later than end date.")
                continue
            filters["start"] = tokens[1]
            filters["end"] = tokens[2]
            refresh()
            continue
        print("Unknown command. Type 'help' for the command list.")


def main(argv=None):
    args = parse_args(argv)

    if args.segment and resolve_segment(args.segment) is None:
        print("Unknown segment type. Use one of:")
        for name in SEGMENT_NAMES:
            print(f"  {name}")
        return 1

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.num_stores, args.num_sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    display = DataDisplay()
    if args.no_interactive:
        segment = resolve_segment(args.segment) if args.segment else None
        filtered = apply_filters(processed, segment, args.start_date, args.end_date)
        display.load_processed_data(filtered)
        return 0

    if args.segment or args.start_date or args.end_date:
        filtered = apply_filters(
            processed,
            resolve_segment(args.segment) if args.segment else None,
            args.start_date,
            args.end_date,
        )
        display.load_processed_data(filtered)
    run_interactive(processed, display)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
