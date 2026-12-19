"""Entry point: python main.py [--model ALGORITHM] [--input FILE_PATH]"""

import sys

from cli import CommandLineInterface


def main(argv=None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    return CommandLineInterface().run(list(argv))


if __name__ == "__main__":
    sys.exit(main())
