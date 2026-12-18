"""Entry point: ``python -m src.store_forecasting_tool`` from the task root."""

from .cli.main import main


if __name__ == "__main__":
    raise SystemExit(main())
