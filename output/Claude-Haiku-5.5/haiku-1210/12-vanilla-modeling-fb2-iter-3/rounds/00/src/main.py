"""Entry point: generate simulated data, run the analytics pipeline and display results."""

import argparse

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="High-value retail store operations analytics.")
    parser.add_argument("--stores", type=int, default=10, help="Number of simulated stores.")
    parser.add_argument("--sales", type=int, default=100, help="Number of simulated sales records.")
    parser.add_argument("--seed", type=int, default=None, help="Random seed for data generation.")
    parser.add_argument("--no-interactive", action="store_true",
                        help="Print the table once and exit instead of starting the interactive mode.")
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

    if args.no_interactive:
        print(display.format_table())
    else:
        display.run_interactive()


if __name__ == "__main__":
    main()
