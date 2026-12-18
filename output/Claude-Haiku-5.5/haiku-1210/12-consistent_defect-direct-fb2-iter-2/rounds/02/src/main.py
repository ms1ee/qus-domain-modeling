"""Command-line entry point: extract, cleanse, analyse and display high-value store data."""

import argparse

try:
    from src.data_generator import DataGenerator
    from src.data_processor import DataProcessor
    from src.display import DataDisplay
except ImportError:  # executed directly as a script from inside src/
    from data_generator import DataGenerator
    from data_processor import DataProcessor
    from display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics."
    )
    parser.add_argument("--stores", type=int, default=10, help="Number of simulated stores.")
    parser.add_argument("--sales", type=int, default=100, help="Number of simulated sales rows.")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="Only print the full table and exit.",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store transactions remain after cleansing and filtering.")
        return

    display = DataDisplay()
    display.load_processed_data(processed)

    print(f"Loaded {len(processed)} transaction rows for "
          f"{processed['store_id'].nunique()} high-value stores.")
    if args.no_interactive:
        print(display.render_table())
        return
    display.run_interactive()


if __name__ == "__main__":
    main()
