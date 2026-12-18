"""Allow ``python -m src.store_forecasting_tool`` to start the CLI."""

from .cli.main import main

if __name__ == "__main__":
    raise SystemExit(main())
