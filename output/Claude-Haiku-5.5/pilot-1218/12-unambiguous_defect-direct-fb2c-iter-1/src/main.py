"""Command-line entry point: generate data, process it and open the interactive query shell."""

import argparse
import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.data_generator import DataGenerator  # noqa: E402
from src.data_processor import DataProcessor  # noqa: E402
from src.display import DataDisplay  # noqa: E402


def run(num_stores, num_sales, seed=None, input_func=input, output_func=print):
    generator = DataGenerator(seed=seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(num_stores, num_sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    display = DataDisplay()
    display.load_processed_data(processed)
    if processed.empty:
        output_func("No high-value store transactions remain after processing.")
    display.run_interactive(input_func=input_func, output_func=output_func)
    return processed


def main():
    parser = argparse.ArgumentParser(description="High-value retail store operations analytics")
    parser.add_argument("--stores", type=int, default=20, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=500, help="number of simulated sales records")
    parser.add_argument("--seed", type=int, default=None, help="random seed for reproducible data")
    args = parser.parse_args()
    run(args.stores, args.sales, seed=args.seed)


if __name__ == "__main__":
    main()
