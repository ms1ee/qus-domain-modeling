"""Allow running the tool with ``python -m src.store_forecasting_tool``."""
from __future__ import annotations

from .cli.main import main

if __name__ == "__main__":
    raise SystemExit(main())
