"""Command-line entry point: generate data, run pipeline, display results interactively.

Run from the project root with:  python -m src.main
"""

import argparse
import sys

try:
    from src.data_generator import DataGenerator
    from src.data_processor import DataProcessor
    from src.display import DataDisplay
except ImportError:  # when executed as: python src/main.py
    from data_generator import DataGenerator
    from data_processor import DataProcessor
    from display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics CLI."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=None, help="random seed for simulation")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="print results and exit without interactive query mode",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    display = DataDisplay()
    display.load_processed_data(processed)

    print(f"High-value store transactions after cleansing: {len(processed)}")
    print()
    print("Segment statistics:")
    print(display.format_segment_statistics())
    print()

    if args.no_interactive:
        display.show()
        return 0

    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
