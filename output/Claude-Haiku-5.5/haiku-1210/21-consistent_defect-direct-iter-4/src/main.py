"""Entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.cli import LotteryCLI  # noqa: E402


def main() -> None:
    LotteryCLI().run()


if __name__ == "__main__":
    main()
