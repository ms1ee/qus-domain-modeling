"""Allow running the package with ``python -m src.store_forecasting_tool``."""

import sys

from .cli.main import main

if __name__ == "__main__":
    sys.exit(main())
