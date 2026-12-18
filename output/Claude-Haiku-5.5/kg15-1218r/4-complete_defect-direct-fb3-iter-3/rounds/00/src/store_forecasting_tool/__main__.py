"""Entry point: python -m src.store_forecasting_tool (run from the task root)."""

import sys

from .cli.main import main

if __name__ == "__main__":
    sys.exit(main())
