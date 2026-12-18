"""Entry point for the Beijing Subway fare calculation CLI.

Run with:  python src/main.py [options]
"""

import os
import sys

# Make the modules located next to this file importable regardless of the
# current working directory.
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from cli import main  # noqa: E402  (import after sys.path adjustment)


if __name__ == "__main__":
    sys.exit(main())
