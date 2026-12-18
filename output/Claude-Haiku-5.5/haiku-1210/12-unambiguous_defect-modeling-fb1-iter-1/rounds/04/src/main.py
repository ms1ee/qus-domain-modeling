"""
Command-line entry point: generates simulated data, runs the analytics pipeline,
displays the results and starts the interactive query loop.

Run with: python src/main.py [--stores N] [--sales N] [--no-interactive]
"""

import argparse

try:
    from src.data_generator import DataGenerator
    from src.data_processor import DataProcessor
    from src.display import DataDisplay
except ImportError:
    from data_generator import DataGenerator
    from data_processor import DataProcessor
    from display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail brand store operations analytics"
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales records")
    parser.add_argument("--no-interactive", action="store_true",
                        help="print the result table and exit")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result_df = processor.process_all()

    display = DataDisplay()
    display.load_processed_data(result_df)

    if result_df.empty:
        print("No high-value store transactions remain after processing.")
        return

    if args.no_interactive:
        display.show()
        display.show_segment_statistics()
    else:
        display.interactive_query()


if __name__ == "__main__":
    main()
