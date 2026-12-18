"""Command-line entry point: run with `python -m src.main` from the project root."""

import argparse
import sys

from src.data_generator import DataGenerator
from src.data_processor import DataProcessor
from src.display import DataDisplay

HELP_TEXT = """Commands:
  all                                 clear all filters and show every record
  segments                            list segment types with statistics
  segment <name>                      filter by RFM segment type (e.g. High-Value Customer)
  dates <YYYY-MM-DD> <YYYY-MM-DD>     filter by transaction date range (inclusive)
  stats                               show segment statistics for current view
  help                                show this help
  quit                                exit
"""


def run_interactive(display):
    state = {"segment": None, "start": None, "end": None}

    def current_view():
        return display.apply_filters(
            segment=state["segment"], start_date=state["start"], end_date=state["end"]
        )

    def describe_filters():
        parts = []
        if state["segment"]:
            parts.append(f"segment={state['segment']}")
        if state["start"] or state["end"]:
            parts.append(f"dates={state['start'] or '*'}..{state['end'] or '*'}")
        return ", ".join(parts) if parts else "no filters"

    print(HELP_TEXT)
    print(f"Filters: {describe_filters()}")
    print(display.render(current_view()))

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
        if cmd == "all":
            state = {"segment": None, "start": None, "end": None}
        elif cmd == "segments":
            print(display.segment_statistics().to_string(index=False))
            print("Segment types: " + "; ".join(display.available_segments()))
            continue
        elif cmd == "segment":
            if not arg:
                print("Usage: segment <name>")
                continue
            if arg.lower() not in [s.lower() for s in display.available_segments()]:
                print(f"Unknown segment '{arg}'. Available: {'; '.join(display.available_segments())}")
                continue
            state["segment"] = arg
        elif cmd == "dates":
            parts = arg.split()
            if len(parts) != 2:
                print("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                continue
            try:
                start = parts[0]
                end = parts[1]
                # validate dates
                import pandas as pd
                pd.to_datetime(start)
                pd.to_datetime(end)
            except (ValueError, TypeError):
                print("Invalid date format. Use YYYY-MM-DD.")
                continue
            state["start"], state["end"] = start, end
        elif cmd == "stats":
            print(display.segment_statistics(current_view()).to_string(index=False))
            continue
        else:
            print(f"Unknown command: {cmd}. Type 'help' for the command list.")
            continue

        print(f"Filters: {describe_filters()}")
        print(display.render(current_view()))


def main(argv=None):
    parser = argparse.ArgumentParser(description="High-value store operations analytics")
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=None, help="random seed for reproducibility")
    args = parser.parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store transactions remain after filtering and cleansing.")
        return 1

    display = DataDisplay()
    display.load_processed_data(processed)
    run_interactive(display)
    return 0


if __name__ == "__main__":
    sys.exit(main())
