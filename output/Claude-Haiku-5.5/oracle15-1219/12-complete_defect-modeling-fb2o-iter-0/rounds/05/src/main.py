"""Command-line entry point: python -m src.main [--stores N] [--sales N]."""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from src.data_generator import DataGenerator
from src.data_processor import DataProcessor
from src.display import DataDisplay


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (simulated data)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    parser.add_argument("--seed", type=int, default=42, help="random seed for the simulation")
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="only print the table, do not start the interactive query session",
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)

    generator = DataGenerator(seed=args.seed)
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    display = DataDisplay()
    display.load_processed_data(processed)

    if not args.no_interactive:
        display.interactive_session()
    return 0


if __name__ == "__main__":
    sys.exit(main())
