"""Entry point: run the Company Team Building Smart Lottery System."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from lottery_system.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
