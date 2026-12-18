"""Entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

from app import LotteryApp


def main():
    if os.name == "nt":
        # Enables ANSI escape sequences in Windows terminals.
        os.system("")
    LotteryApp().run()


if __name__ == "__main__":
    sys.exit(main())
