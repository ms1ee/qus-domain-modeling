"""Allow the simulator to be started with ``python -m src``."""

from .main import main

if __name__ == "__main__":
    raise SystemExit(main())
