"""Command-line entry point: generate simulated data, run the analytics
pipeline, display the high-value store table and start interactive query."""

import argparse
import sys

try:
    from src.data_generator import DataGenerator
    from src.data_processor import DataProcessor
    from src.display import DataDisplay
except ImportError:  # pragma: no cover - fallback when run as python src/main.py
    from data_generator import DataGenerator
    from data_processor import DataProcessor
    from display import DataDisplay


def build_parser():
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (CLI)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales records")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="print the table and exit without the interactive query prompt",
    )
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    display = DataDisplay()
    if processed.empty:
        print("No high-value store transactions remain after processing.")
        return 0

    display.load_processed_data(processed)

    print("=== Segment statistics ===")
    display.show(display.segment_statistics_table())
    print()
    print("=== High-value store operations table ===")
    display.show()

    if not args.no_interactive:
        print()
        display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
