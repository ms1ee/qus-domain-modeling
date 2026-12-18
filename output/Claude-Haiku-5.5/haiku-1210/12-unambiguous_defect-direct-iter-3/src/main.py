"""Command-line entry point: generate data, run the analytics pipeline, display results."""
import argparse
import sys

from src.data_generator import DataGenerator
from src.data_processor import DataProcessor
from src.display import DataDisplay


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=None, help="random seed for reproducibility")
    parser.add_argument(
        "--no-interactive", action="store_true", help="print the table and exit"
    )
    args = parser.parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    if result.empty:
        print("No high-value stores with valid transactions were found.")
        return 0

    stats = processor.segment_statistics(result)
    print("Segment statistics:")
    if not stats.empty:
        stats_out = stats.copy()
        stats_out["store_ratio"] = (stats_out["store_ratio"] * 100).round(2).astype(str) + "%"
        stats_out["amount_ratio"] = (stats_out["amount_ratio"] * 100).round(2).astype(str) + "%"
        print(stats_out.to_string(index=False))
    print()

    display = DataDisplay()
    display.load_processed_data(result)

    if args.no_interactive:
        print(display.render_table())
        return 0

    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
