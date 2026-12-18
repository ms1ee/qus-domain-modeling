"""Allow running the package with ``python -m lottery_system`` from the src directory."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
