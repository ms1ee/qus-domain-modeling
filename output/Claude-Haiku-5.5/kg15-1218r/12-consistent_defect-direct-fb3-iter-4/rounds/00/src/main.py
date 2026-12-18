"""Entry point: generate simulated data, process it and launch the interactive display.

Run from the project root with:  python -m src.main
"""

import argparse

from src.data_generator import DataGenerator
from src.data_processor import DataProcessor
from src.display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="High-value store operations analytics")
    parser.add_argument("--stores", type=int, default=50, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=500, help="number of simulated sales rows")
    parser.add_argument("--no-interactive", action="store_true", help="only print the full table")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    display = DataDisplay()
    display.load_processed_data(result)

    if args.no_interactive:
        print(display.format_table())
        print()
        print(display.format_statistics(display.segment_statistics()))
    else:
        display.run_interactive()


if __name__ == "__main__":
    main()
