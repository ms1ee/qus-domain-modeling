"""Entry point: python -m src [--user-id ID] [--name NAME] [command]"""

import sys

from src.cli import main

if __name__ == "__main__":
    sys.exit(main())
