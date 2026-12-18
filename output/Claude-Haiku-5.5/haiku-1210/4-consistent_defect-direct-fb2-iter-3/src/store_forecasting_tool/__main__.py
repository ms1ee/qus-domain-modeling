"""Allow the tool to be started with: python -m src.store_forecasting_tool"""

from .cli.main import run

if __name__ == "__main__":
    raise SystemExit(run())
