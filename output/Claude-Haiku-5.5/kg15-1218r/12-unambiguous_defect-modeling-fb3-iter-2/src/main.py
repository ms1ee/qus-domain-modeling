"""Command-line entry point for high-value retail store operations analytics."""

import argparse
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import pandas as pd  # noqa: E402

from data_generator import DataGenerator  # noqa: E402
from data_processor import DataProcessor, SEGMENT_NAMES  # noqa: E402
from display import DataDisplay  # noqa: E402


HELP_TEXT = """
Commands:
  help                         Show this help text
  segments                     Show segment store-count and amount-contribution proportions
  segment <name>               Filter by RFM segment type (e.g. segment High-Value Customer)
  segment all                  Clear the segment filter
  dates <start> <end>          Filter by inclusive date range, YYYY-MM-DD YYYY-MM-DD
  dates all                    Clear the date filter
  reset                        Clear all filters
  quit                         Exit

Segment types:
  """ + "\n  ".join(SEGMENT_NAMES) + "\n"


def _parse_args(argv):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics command-line tool."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--segment", default=None, help="initial RFM segment filter")
    parser.add_argument("--start", default=None, help="initial start date (YYYY-MM-DD)")
    parser.add_argument("--end", default=None, help="initial end date (YYYY-MM-DD)")
    parser.add_argument(
        "--non-interactive",
        action="store_true",
        help="print the filtered table once and exit",
    )
    return parser.parse_args(argv)


def _print_view(display, state):
    table = display.query(segment=state["segment"], start=state["start"], end=state["end"])
    seg_text = state["segment"] if state["segment"] else "all"
    if state["start"] is not None or state["end"] is not None:
        start_text = state["start"].strftime("%Y-%m-%d") if state["start"] is not None else "-"
        end_text = state["end"].strftime("%Y-%m-%d") if state["end"] is not None else "-"
        date_text = f"{start_text} .. {end_text}"
    else:
        date_text = "all"
    stores = display.store_count(segment=state["segment"], start=state["start"], end=state["end"])
    print(
        f"\nFilters -> segment: {seg_text} | dates: {date_text} | "
        f"rows: {len(table)} | stores: {stores}"
    )
    print(display.render_table(table))
    print()


def _canonical_segment(text, lookup):
    return lookup.get(text.strip().lower())


def _interactive(display, processor_stats_display, state):
    print(HELP_TEXT)
    _print_view(display, state)
    lookup = {name.lower(): name for name in SEGMENT_NAMES}
    while True:
        try:
            line = input("store-ops> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        line = line.strip()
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
            print()
            print(processor_stats_display.render_segment_statistics())
            print()
            continue
        if cmd == "segment":
            if not arg or arg.lower() in ("all", "none"):
                state["segment"] = None
            else:
                canonical = _canonical_segment(arg, lookup)
                if canonical is None:
                    print(f"Unknown segment type: '{arg}'. Type 'help' to list segment types.")
                    continue
                state["segment"] = canonical
        elif cmd == "dates":
            tokens = arg.split()
            if not tokens or tokens == ["all"]:
                state["start"] = None
                state["end"] = None
            elif len(tokens) == 2:
                try:
                    start = pd.to_datetime(tokens[0])
                    end = pd.to_datetime(tokens[1])
                except (ValueError, TypeError):
                    print("Invalid date format. Use YYYY-MM-DD.")
                    continue
                if start > end:
                    print("Start date must not be later than end date.")
                    continue
                state["start"] = start
                state["end"] = end
            else:
                print("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD> | dates all")
                continue
        elif cmd == "reset":
            state["segment"] = None
            state["start"] = None
            state["end"] = None
        else:
            print(f"Unknown command: '{cmd}'. Type 'help' for the command list.")
            continue
        _print_view(display, state)


def main(argv=None):
    args = _parse_args(argv)

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store transactions remain after processing.")
        return 1

    display = DataDisplay()
    display.load_processed_data(processed)

    state = {"segment": None, "start": None, "end": None}
    if args.segment:
        lookup = {name.lower(): name for name in SEGMENT_NAMES}
        canonical = _canonical_segment(args.segment, lookup)
        if canonical is None:
            print(f"Unknown segment type: '{args.segment}'")
            return 2
        state["segment"] = canonical
    try:
        if args.start:
            state["start"] = pd.to_datetime(args.start)
        if args.end:
            state["end"] = pd.to_datetime(args.end)
    except (ValueError, TypeError):
        print("Invalid date format. Use YYYY-MM-DD.")
        return 2

    print(f"Processed {len(processed)} transaction rows across "
          f"{processed['store_id'].nunique()} high-value stores.")

    if args.non_interactive:
        print(display.render_segment_statistics())
        _print_view(display, state)
        return 0

    _interactive(display, display, state)
    return 0


if __name__ == "__main__":
    sys.exit(main())
