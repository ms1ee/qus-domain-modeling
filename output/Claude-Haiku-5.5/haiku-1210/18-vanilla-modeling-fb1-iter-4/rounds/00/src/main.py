"""Entry point: python main.py [--model ALGORITHM] [--input FILE_PATH]"""

import sys

from cli import CommandLineInterface


if __name__ == "__main__":
    sys.exit(CommandLineInterface().run(sys.argv[1:]))
