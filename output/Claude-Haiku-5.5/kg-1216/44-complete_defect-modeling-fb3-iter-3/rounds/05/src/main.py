"""Entry point of the Beijing Subway fare calculation program.

Run from the project root with:
    python -m src.main [options]
or directly:
    python src/main.py [options]
"""

import os
import sys


def _entry() -> int:
    """Import the CLI and run it, making the project root importable if needed."""
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if project_root not in sys.path:
        sys.path.insert(0, project_root)
    from src.cli import main
    return main()


if __name__ == "__main__":
    sys.exit(_entry())
