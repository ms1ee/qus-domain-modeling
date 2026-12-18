"""Command-line entry point for the high-value store operations analytics tool."""

import argparse

try:
    from src.data_generator import DataGenerator
    from src.data_processor import DataProcessor
    from src.display import DataDisplay
except ImportError:  # pragma: no cover - fallback when run as a script inside src/
    from data_generator import DataGenerator
    from data_processor import DataProcessor
    from display import DataDisplay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (RFM + STL + interactive query)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores (default: 10)")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows (default: 100)")
    parser.add_argument("--seed", type=int, default=None, help="random seed for reproducible simulation")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="print the result table once and exit instead of starting the interactive query",
    )
    return parser.parse_args(argv)


def run(argv=None):
    args = parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store transactions remain after cleansing. Try more stores or sales.")
        return 0

    stats = processor.segment_statistics(processed)
    print("RFM segment statistics:")
    print(
        stats.assign(
            store_ratio=stats["store_ratio"].map(lambda v: f"{v:.2%}"),
            amount_ratio=stats["amount_ratio"].map(lambda v: f"{v:.2%}"),
            amount_total=stats["amount_total"].map(lambda v: f"{v:,.2f}"),
        ).to_string(index=False)
    )
    print()

    display = DataDisplay()
    display.load_processed_data(processed)
    if args.no_interactive:
        print(display.render_table())
    else:
        display.run_interactive()
    return 0


def main():
    raise SystemExit(run())


if __name__ == "__main__":
    main()
