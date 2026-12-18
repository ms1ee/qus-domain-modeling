"""Entry point for the Cheng Qingdao District 1 Lottery System."""

import os

from modules.cli import LotteryCLI


def main():
    if os.name == "nt":
        # Enables ANSI escape sequences in classic Windows consoles.
        os.system("")
    LotteryCLI().run()


if __name__ == "__main__":
    main()
