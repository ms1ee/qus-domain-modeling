"""Command-line entry point for retail high-value store operations analytics."""

import argparse
import sys

import pandas as pd

try:
    from src.data_generator import DataGenerator
    from src.data_processor import DataProcessor
    from src.display import DataDisplay
except ImportError:  # when executed as "python src/main.py"
    from data_generator import DataGenerator
    from data_processor import DataProcessor
    from display import DataDisplay


MENU = """
==== High-Value Store Operations Analytics ====
1) Show all records
2) Filter by RFM segment type
3) Filter by date range
4) Segment statistics
5) Quit
"""


def _prompt_date(label):
    text = input(f"{label} (YYYY-MM-DD, blank to skip): ").strip()
    if not text:
        return None
    try:
        return pd.to_datetime(text)
    except (ValueError, TypeError):
        print(f"Invalid date: {text}")
        return "invalid"


def interactive_loop(display):
    while True:
        print(MENU)
        try:
            choice = input("Select an option: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if choice == "1":
            display.show()
        elif choice == "2":
            segments = display.available_segments()
            if not segments:
                print("No segments available.")
                continue
            for idx, seg in enumerate(segments, 1):
                print(f"  {idx}) {seg}")
            try:
                seg_input = input("Enter segment name or number: ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if seg_input.isdigit() and 1 <= int(seg_input) <= len(segments):
                seg_name = segments[int(seg_input) - 1]
            else:
                seg_name = seg_input
            display.show(display.filter_by_segment(seg_name))
        elif choice == "3":
            start = _prompt_date("Start date")
            if start == "invalid":
                continue
            end = _prompt_date("End date")
            if end == "invalid":
                continue
            display.show(display.filter_by_date_range(start, end))
        elif choice == "4":
            stats = display.segment_statistics()
            if stats.empty:
                print("No statistics available.")
            else:
                print(stats.to_string(index=False))
        elif choice == "5":
            break
        else:
            print("Unknown option, please try again.")


def main(argv=None):
    parser = argparse.ArgumentParser(description="High-value retail store operations analytics")
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales records")
    parser.add_argument("--seed", type=int, default=42, help="random seed for simulated data")
    parser.add_argument("--no-interactive", action="store_true", help="print the table and exit")
    args = parser.parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    display = DataDisplay()
    display.load_processed_data(result)

    if result.empty:
        print("No high-value store records remain after filtering and cleansing.")
        return 0

    display.show()
    if not args.no_interactive:
        interactive_loop(display)
    return 0


if __name__ == "__main__":
    sys.exit(main())
