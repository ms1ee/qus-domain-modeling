"""Command-line entry point. Run from the project root with: python -m src.main"""

import argparse
import sys

from src.data_generator import DataGenerator
from src.data_processor import DataProcessor
from src.display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales records")
    parser.add_argument("--seed", type=int, default=42, help="random seed for simulated data")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="print the table and statistics without entering query mode",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    if result.empty:
        print("No high-value store records remain after cleansing and filtering.")
        return 1

    stats = processor.segment_statistics(result)
    display = DataDisplay()
    display.load_processed_data(result)

    print(
        f"Loaded {result['store_id'].nunique()} high-value store(s) "
        f"with {len(result)} transaction record(s).\n"
    )
    print("Segment statistics:")
    print(display.format_segment_statistics(stats))
    print()

    if args.no_interactive:
        display.print_table()
        return 0

    display.run_interactive(stats_df=stats)
    return 0


if __name__ == "__main__":
    sys.exit(main())
