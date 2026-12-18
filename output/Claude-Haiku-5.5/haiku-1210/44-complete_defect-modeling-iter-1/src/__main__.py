"""Allow running the package with ``python -m src`` from the project root."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from main import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
