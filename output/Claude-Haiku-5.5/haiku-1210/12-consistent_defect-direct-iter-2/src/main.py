"""Command-line entry point: generate data, process it, and interactively query results."""

import sys

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay

MENU = """
========== High-Value Store Operations Analytics ==========
1. Show all records
2. Show segment statistics
3. Filter by RFM segment type
4. Filter by transaction date range
5. Show available segment types
6. Reset filter to all records
0. Quit
"""


def build_processed_data(num_stores, num_sales):
    store_df, sales_df, warehouse_df = DataGenerator().generate_all_data(num_stores, num_sales)
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    return processor.process_all()


def interactive_loop(display):
    current = display.data
    while True:
        print(MENU)
        print(f"Current result rows: {len(current)}")
        try:
            choice = input("Select an option: ").strip()
        except EOFError:
            print()
            break

        if choice == "0":
            break
        elif choice == "1":
            current = display.data
            display.show_table(current)
        elif choice == "2":
            display.show_segment_statistics(current)
        elif choice == "3":
            print("Available segment types: " + ", ".join(display.list_segments()))
            try:
                seg = input("Enter segment type: ").strip()
            except EOFError:
                break
            current = display.filter_by_segment(seg)
            if current.empty:
                print(f"No records found for segment '{seg}'.")
            else:
                display.show_table(current)
        elif choice == "4":
            try:
                start = input("Start date (YYYY-MM-DD, blank for none): ").strip() or None
                end = input("End date (YYYY-MM-DD, blank for none): ").strip() or None
            except EOFError:
                break
            try:
                current = display.filter_by_date_range(start, end)
            except (ValueError, TypeError) as exc:
                print(f"Invalid date: {exc}")
                continue
            if current.empty:
                print("No records found in the given date range.")
            else:
                display.show_table(current)
        elif choice == "5":
            for seg in display.list_segments():
                print(f"- {seg}")
        elif choice == "6":
            current = display.data
            display.show_table(current)
        else:
            print("Unknown option, please try again.")


def run(num_stores=20, num_sales=200):
    processed = build_processed_data(num_stores, num_sales)
    display = DataDisplay()
    display.load_processed_data(processed)

    if processed.empty:
        print("No high-value store records available after processing.")
        return

    print(f"Loaded {len(processed)} processed transaction records.")
    interactive_loop(display)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    num_stores = int(argv[0]) if len(argv) > 0 else 20
    num_sales = int(argv[1]) if len(argv) > 1 else 200
    run(num_stores, num_sales)


if __name__ == "__main__":
    main()
