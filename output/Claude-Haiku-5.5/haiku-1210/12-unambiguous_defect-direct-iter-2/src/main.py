"""Command-line entry point for the high-value store operations analytics tool."""

import argparse
import sys

try:
    from .data_generator import DataGenerator
    from .data_processor import DataProcessor
    from .display import DataDisplay
except ImportError:  # executed as a script from within src/
    from data_generator import DataGenerator
    from data_processor import DataProcessor
    from display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales records")
    parser.add_argument("--no-interactive", action="store_true",
                        help="print the table once and exit instead of starting the query prompt")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    # Extraction (simulated multi-source tables)
    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    # Cleansing, feature engineering and segmentation
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store records remain after processing.")
        return 1

    # Visualization and interaction
    display = DataDisplay()
    display.load_processed_data(processed)

    print(f"Processed {len(processed)} transaction rows across "
          f"{processed['store_id'].nunique()} high-value stores.")
    print("\nSegment statistics:")
    print(display.render_segment_statistics())
    print()

    if args.no_interactive:
        print(display.render_table())
    else:
        display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
