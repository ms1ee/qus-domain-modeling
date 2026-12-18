import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_generator import DataGenerator  # noqa: E402
from data_processor import DataProcessor, SEGMENT_NAMES  # noqa: E402
from display import DataDisplay  # noqa: E402


HELP_TEXT = """Commands:
  all                         Clear all filters and show every record
  segment <name>              Filter by RFM segment type (e.g. High-Value Customer)
  segment clear               Remove the segment filter
  dates <YYYY-MM-DD> <YYYY-MM-DD>   Filter by transaction date range
  dates clear                 Remove the date filter
  stats                       Show segment statistics for current view
  segments                    List available segment types
  help                        Show this help
  quit                        Exit
"""


def _show(display, state):
    df = display.data
    if state["segment"]:
        df = display.filter_by_segment(state["segment"], df)
    if state["start"] or state["end"]:
        df = display.filter_by_date_range(state["start"], state["end"], df)
    print(f"Records: {len(df)}")
    display.print_table(df)
    return df


def main():
    num_stores = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    num_sales = int(sys.argv[2]) if len(sys.argv) > 2 else 100

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(num_stores, num_sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    display = DataDisplay()
    display.load_processed_data(processed)

    state = {"segment": None, "start": None, "end": None}
    print("Retail Brand High-Value Store Operations Analytics")
    print(HELP_TEXT)
    _show(display, state)

    while True:
        try:
            raw = input("\nquery> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        line = raw.strip()
        if not line:
            continue
        lower = line.lower()

        if lower in ("quit", "exit"):
            break
        elif lower == "help":
            print(HELP_TEXT)
        elif lower == "all":
            state.update(segment=None, start=None, end=None)
            _show(display, state)
        elif lower == "segments":
            for name in SEGMENT_NAMES:
                print(name)
        elif lower == "stats":
            display.print_statistics(_current_view(display, state))
        elif lower.startswith("segment"):
            name = line[len("segment"):].strip()
            if not name or name.lower() == "clear":
                state["segment"] = None
                _show(display, state)
            else:
                matched = [s for s in SEGMENT_NAMES if s.lower() == name.lower()]
                if not matched:
                    print(f"Unknown segment '{name}'. Use 'segments' to list valid types.")
                    continue
                state["segment"] = matched[0]
                _show(display, state)
        elif lower.startswith("dates"):
            parts = line.split()
            if len(parts) == 2 and parts[1].lower() == "clear":
                state["start"] = None
                state["end"] = None
                _show(display, state)
            elif len(parts) == 3:
                try:
                    start = str(__import__("pandas").to_datetime(parts[1]).date())
                    end = str(__import__("pandas").to_datetime(parts[2]).date())
                except (ValueError, TypeError):
                    print("Invalid date format. Use YYYY-MM-DD.")
                    continue
                state["start"], state["end"] = start, end
                _show(display, state)
            else:
                print("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD> | dates clear")
        else:
            print("Unknown command. Type 'help' for the command list.")


def _current_view(display, state):
    df = display.data
    if state["segment"]:
        df = display.filter_by_segment(state["segment"], df)
    if state["start"] or state["end"]:
        df = display.filter_by_date_range(state["start"], state["end"], df)
    return df


if __name__ == "__main__":
    main()
