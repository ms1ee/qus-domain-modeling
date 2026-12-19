"""Allow ``python -m main`` style execution from the src directory."""

import sys

from main import main

if __name__ == "__main__":
    sys.exit(main())
