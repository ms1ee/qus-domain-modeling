"""Entry point: ``python -m src.store_forecasting_tool``."""

import sys

from .cli.app import main


if __name__ == "__main__":
    sys.exit(main())
