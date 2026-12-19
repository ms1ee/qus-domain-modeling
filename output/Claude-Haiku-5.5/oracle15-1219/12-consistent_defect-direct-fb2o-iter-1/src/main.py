"""Command-line entry point for the high-value store operations analytics tool."""

import argparse
import sys

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay


def _format_stats(stats):
    view = stats.copy()
    view["store_ratio"] = view["store_ratio"].map(lambda v: f"{v:.2%}")
    view["amount_ratio"] = view["amount_ratio"].map(lambda v: f"{v:.2%}")
    view["total_amount"] = view["total_amount"].map(lambda v: f"{v:,.2f}")
    return view.to_string(index=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description="High-value retail store operations analytics")
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales records")
    parser.add_argument("--seed", type=int, default=None, help="random seed for simulated data")
    args = parser.parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    if result.empty:
        print("No high-value store transactions remain after filtering and cleansing.")
        return 0

    print("RFM segment statistics:")
    print(_format_stats(processor.segment_statistics(result)))
    print()

    display = DataDisplay()
    display.load_processed_data(result)
    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
