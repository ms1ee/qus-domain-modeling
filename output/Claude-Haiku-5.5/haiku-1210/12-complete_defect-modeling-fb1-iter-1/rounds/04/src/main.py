"""Entry point: generate simulated data, process it and open the interactive display.

Usage:
    python src/main.py [num_stores] [num_sales]
"""

import sys

from data_generator import DataGenerator
from data_processor import DataProcessor
from display import DataDisplay


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    num_stores = int(argv[0]) if len(argv) > 0 else 10
    num_sales = int(argv[1]) if len(argv) > 1 else 100

    generator = DataGenerator()
    store_df, sales_df, warehouse_df = generator.generate_all_data(num_stores, num_sales)

    processor = DataProcessor()
    processor.load_data(store_df, sales_df, warehouse_df)
    result = processor.process_all()

    if result.empty:
        print("No high-value store records remain after processing.")
        return 1

    DataDisplay().load_processed_data(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
