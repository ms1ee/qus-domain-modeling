"""Convenience entry point: python src/main.py"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from lottery_system.cli import main  # noqa: E402

if __name__ == "__main__":
    main()
