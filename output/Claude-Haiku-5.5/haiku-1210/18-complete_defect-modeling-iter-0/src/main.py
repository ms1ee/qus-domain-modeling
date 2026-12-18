"""Entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]
"""
import sys

from cli import CommandLineInterface


def main():
    cli = CommandLineInterface(sys.argv[1:])
    return cli.run()


if __name__ == "__main__":
    sys.exit(main())
