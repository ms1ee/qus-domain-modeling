"""Allow ``python -m src`` as an alias for ``python -m src.repl``."""

from src.repl import main

if __name__ == "__main__":
    main()
