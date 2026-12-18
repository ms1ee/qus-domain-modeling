"""Allow running the interpreter with ``python -m src``."""

from src.repl import main

if __name__ == "__main__":
    raise SystemExit(main())
