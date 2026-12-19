"""Command-line entry point for the high-value store operations analytics tool.

Run from the project root with:  python src/main.py
"""

import argparse

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay


def run(num_stores, num_sales, seed=42, interactive=True, input_func=input, output_func=print):
    generator = DataGenerator(seed=seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(num_stores, num_sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    display = DataDisplay()
    display.load_processed_data(result)

    if interactive:
        display.run_interactive(
            input_func=input_func,
            output_func=output_func,
            stats_provider=lambda: processor.segment_statistics(result),
        )
    else:
        output_func(display.render_table())
        output_func("")
        output_func("Segment statistics:")
        output_func(display.render_statistics(processor.segment_statistics(result)))
    return result


def build_parser():
    parser = argparse.ArgumentParser(
        description="Operational analytics for high-value retail brand stores."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=42, help="random seed for simulated data")
    parser.add_argument(
        "--batch",
        action="store_true",
        help="print the table and statistics without starting the interactive query",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.stores < 1 or args.sales < 0:
        parser.error("--stores must be >= 1 and --sales must be >= 0")
    run(
        num_stores=args.stores,
        num_sales=args.sales,
        seed=args.seed,
        interactive=not args.batch,
    )


if __name__ == "__main__":
    main()
