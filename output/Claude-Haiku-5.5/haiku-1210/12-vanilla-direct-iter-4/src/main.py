"""Command-line entry point for the high-value store operations analytics tool."""

import argparse

try:
    from src.data_generator import DataGenerator
    from src.data_processor import DataProcessor
    from src.display import DataDisplay
except ImportError:  # pragma: no cover - allows running as `python src/main.py`
    from data_generator import DataGenerator
    from data_processor import DataProcessor
    from display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (RFM + STL)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=42, help="random seed for simulated data")
    parser.add_argument(
        "--no-interactive", action="store_true", help="print results and exit without prompting"
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    # 1. Extraction (simulated sources)
    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    # 2. Cleansing, feature engineering and segmentation
    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    if result.empty:
        print("No high-value store records remain after cleansing.")
        return 0

    # 3. Visualization and interaction
    stats = processor.segment_statistics(result)
    display = DataDisplay()
    display.load_processed_data(result)

    print("=== High-Value Store Operations Table ===")
    display.print_table()
    print()
    print("=== Segment Statistics ===")
    display.print_segment_statistics(stats)
    print()

    if not args.no_interactive:
        display.run_interactive(stats)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
