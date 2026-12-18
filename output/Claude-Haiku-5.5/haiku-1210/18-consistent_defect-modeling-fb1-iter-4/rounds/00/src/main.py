"""Entry point: python main.py [--model ALGORITHM] [--input FILE_PATH]"""

import sys

from cli import CommandLineInterface


def main(argv=None) -> int:
    """Run the command-line interface and return an exit status."""
    return CommandLineInterface().run(argv)


if __name__ == "__main__":
    sys.exit(main())
