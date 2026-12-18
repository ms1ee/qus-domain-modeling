"""Entry point: generate simulated data, process it and open the query console.

Run from the project root with:
    python -m src.main [num_stores] [num_sales]
"""

import sys

from src.data_generator import DataGenerator
from src.data_processor import DataProcessor
from src.display import DataDisplay


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    num_stores = int(argv[0]) if len(argv) > 0 else 10
    num_sales = int(argv[1]) if len(argv) > 1 else 100

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(num_stores, num_sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    processed = processor.process_all()

    if processed.empty:
        print("No high-value store transactions remain after cleansing.")
        return 1

    display = DataDisplay()
    display.load_processed_data(processed)
    display.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
