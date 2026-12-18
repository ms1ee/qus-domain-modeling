"""Command-line entry point for the high-value store operations analytics tool."""

import argparse
import sys

import pandas as pd

from data_generator import DataGenerator
from data_processor import DataProcessor, SEGMENT_ORDER
from display import DataDisplay


HELP_TEXT = """Commands:
  table                     show the current filtered table
  segments                  list the segment types
  segment <name>            filter by segment type (e.g. segment High-Value Customer)
  dates <start> <end>       filter by transaction date range (YYYY-MM-DD)
  stats                     show segment statistics (store and amount proportions)
  reset                     clear all filters
  help                      show this help
  quit                      exit
"""


def _refresh(display, state):
    view = display.apply_filters(
        segment=state["segment"], start=state["start"], end=state["end"]
    )
    filters = []
    if state["segment"]:
        filters.append(f"segment={state['segment']}")
    if state["start"]:
        filters.append(f"start={state['start']}")
    if state["end"]:
        filters.append(f"end={state['end']}")
    print(f"\nFilters: {', '.join(filters) if filters else 'none'} | rows: {len(view)}")
    display.show_table(view)


def _match_segment(name):
    lowered = name.strip().lower()
    for seg in SEGMENT_ORDER:
        if seg.lower() == lowered:
            return seg
    return None


def run_interactive(display, state):
    print(HELP_TEXT)
    _refresh(display, state)
    while True:
        try:
            line = input("analytics> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line:
            continue

        parts = line.split(maxsplit=1)
        command = parts[0].lower()
        argument = parts[1] if len(parts) > 1 else ""

        try:
            if command in ("quit", "exit", "q"):
                break
            elif command == "help":
                print(HELP_TEXT)
            elif command == "table":
                _refresh(display, state)
            elif command == "segments":
                for seg in SEGMENT_ORDER:
                    print(f"  - {seg}")
            elif command == "segment":
                if not argument:
                    state["segment"] = None
                else:
                    matched = _match_segment(argument)
                    if matched is None:
                        print(f"Unknown segment '{argument}'. Use 'segments' to list valid types.")
                        continue
                    state["segment"] = matched
                _refresh(display, state)
            elif command == "dates":
                tokens = argument.split()
                if len(tokens) != 2:
                    print("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                start, end = tokens
                old_start, old_end = state["start"], state["end"]
                state["start"], state["end"] = start, end
                try:
                    display.apply_filters(start=start, end=end)
                except ValueError as exc:
                    state["start"], state["end"] = old_start, old_end
                    print(f"Error: {exc}")
                    continue
                _refresh(display, state)
            elif command == "stats":
                stats = display.segment_statistics()
                print()
                print(display.format_statistics(stats))
            elif command == "reset":
                state["segment"], state["start"], state["end"] = None, None, None
                _refresh(display, state)
            else:
                print(f"Unknown command '{command}'. Type 'help' for the command list.")
        except (ValueError, RuntimeError) as exc:
            print(f"Error: {exc}")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=42, help="random seed for simulated data")
    parser.add_argument("--segment", type=str, default=None, help="initial segment filter")
    parser.add_argument("--start", type=str, default=None, help="initial start date (YYYY-MM-DD)")
    parser.add_argument("--end", type=str, default=None, help="initial end date (YYYY-MM-DD)")
    parser.add_argument(
        "--non-interactive", action="store_true", help="print results and exit"
    )
    args = parser.parse_args(argv)

    try:
        generator = DataGenerator(seed=args.seed)
        store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store transactions remain after filtering and cleansing.")
        return 0

    display = DataDisplay()
    display.load_processed_data(processed)

    print(
        f"Processed {len(processed)} transaction rows across "
        f"{processed['store_id'].nunique()} high-value stores."
    )

    state = {"segment": None, "start": None, "end": None}
    if args.segment:
        matched = _match_segment(args.segment)
        if matched is None:
            print(f"Unknown segment '{args.segment}'.")
            return 1
        state["segment"] = matched
    if args.start or args.end:
        try:
            display.apply_filters(start=args.start, end=args.end)
        except ValueError as exc:
            print(f"Error: {exc}")
            return 1
        state["start"], state["end"] = args.start, args.end

    if args.non_interactive:
        _refresh(display, state)
        print()
        print(display.format_statistics(display.segment_statistics()))
        return 0

    run_interactive(display, state)
    return 0


if __name__ == "__main__":
    sys.exit(main())
