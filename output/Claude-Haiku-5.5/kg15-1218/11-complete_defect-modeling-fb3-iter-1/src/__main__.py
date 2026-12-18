"""Allow the platform to be executed with ``python -m src``."""

from src.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
