"""Command-line entry point for the high-value store operations analytics tool."""

import argparse
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_generator import DataGenerator  # noqa: E402
from data_processor import DataProcessor  # noqa: E402
from display import DataDisplay  # noqa: E402


MENU_TEXT = """
Options:
  1 - Filter by segment type
  2 - Filter by date range (YYYY-MM-DD)
  3 - Clear all filters
  4 - Show segment statistics
  q - Quit
"""


def build_parser():
    parser = argparse.ArgumentParser(description="High-value retail store operations analytics")
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=42, help="random seed for simulated data")
    return parser


def _print_statistics(processor, all_df):
    stats = processor.segment_statistics(all_df)
    if stats.empty:
        print("No segment statistics available.")
        return
    printable = stats.copy()
    printable["store_share"] = printable["store_share"].map(lambda v: f"{v:.2%}")
    printable["amount_contribution_share"] = printable["amount_contribution_share"].map(
        lambda v: f"{v:.2%}"
    )
    printable["amount_total"] = printable["amount_total"].map(lambda v: f"{v:,.2f}")
    print("\nSegment statistics:")
    print(printable.to_string(index=False))


def _choose_segment(display):
    segments = display.available_segments()
    if not segments:
        print("No segment types available.")
        return None
    print("\nAvailable segment types:")
    for idx, name in enumerate(segments, start=1):
        print(f"  {idx} - {name}")
    print("  (blank = clear segment filter)")
    text = input("Enter number or segment name: ").strip()
    if not text:
        return None
    if text.isdigit():
        pos = int(text)
        if 1 <= pos <= len(segments):
            return segments[pos - 1]
        print("Invalid segment number.")
        return "__invalid__"
    for name in segments:
        if name.lower() == text.lower():
            return name
    print("Unknown segment type.")
    return "__invalid__"


def _parse_date(text):
    text = text.strip()
    if not text:
        return None
    return datetime.strptime(text, "%Y-%m-%d")


def interactive_loop(display, processor):
    all_df = display.processed_df
    segment = None
    start = None
    end = None

    display_table_state = None
    while True:
        base = display.filter_by_segment(segment, df=all_df)
        view = display.filter_by_date_range(start, end, df=base)
        print(
            f"\nFilters -> segment: {segment or 'ALL'} | "
            f"start: {start.strftime('%Y-%m-%d') if start else '-'} | "
            f"end: {end.strftime('%Y-%m-%d') if end else '-'} | rows: {len(view)}"
        )
        display.show_table(view)
        print(MENU_TEXT)

        try:
            choice = input("Select option: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            break

        if choice == "1":
            selected = _choose_segment(display)
            if selected == "__invalid__":
                continue
            segment = selected
        elif choice == "2":
            try:
                new_start = _parse_date(input("Start date (blank = no lower bound): "))
                new_end = _parse_date(input("End date (blank = no upper bound): "))
            except ValueError:
                print("Invalid date format. Use YYYY-MM-DD.")
                continue
            if new_start and new_end and new_start > new_end:
                print("Start date must not be later than end date.")
                continue
            start, end = new_start, new_end
        elif choice == "3":
            segment = None
            start = None
            end = None
        elif choice == "4":
            _print_statistics(processor, all_df)
        elif choice in ("q", "quit", "exit"):
            print("Goodbye.")
            break
        else:
            print("Unknown option.")


def main(argv=None):
    args = build_parser().parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store records remain after cleansing and filtering.")
        return 0

    display = DataDisplay()
    display.load_processed_data(processed)

    print(f"Loaded {len(processed)} high-value transaction rows.")
    _print_statistics(processor, display.processed_df)
    print()
    display.show_table()

    interactive_loop(display, processor)
    return 0


if __name__ == "__main__":
    sys.exit(main())
