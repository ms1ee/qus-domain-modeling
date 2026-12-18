"""Entry point for the Cheng Qingdao District 1 Lottery System."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import App  # noqa: E402


if __name__ == "__main__":
    App().run()
