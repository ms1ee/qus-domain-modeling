"""Command-line entry point: generate data, process it, and run the interactive display.

Run with:  python -m src.main --stores 10 --sales 100
"""

from __future__ import annotations

import argparse
import sys
from typing import Optional, Sequence

from .data_generator import DataGenerator
from .data_processor import DataProcessor
from .display import DataDisplay


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="High-value retail store operations analytics (CLI)."
    )
    parser.add_argument("--stores", type=int, default=10, help="number of simulated stores")
    parser.add_argument("--sales", type=int, default=100, help="number of simulated sales rows")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(args.stores, args.sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    if result.empty:
        print("No high-value store transactions remain after cleansing.")
        return 1

    display = DataDisplay()
    display.load_processed_data(result)
    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
